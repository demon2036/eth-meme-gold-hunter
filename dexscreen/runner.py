from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

from dexscreen.alerts import emit_console, emit_jsonl
from dexscreen.config import DexscreenConfig
from dexscreen.detectors.old_coin_revival import OldCoinRevivalDetector
from dexscreen.market_api import MarketApiClient
from dexscreen.models import OneMinuteMover, PoolMetadata
from dexscreen.debot import enrich_rows_with_debot_kol, kol_priority_tuple
from dexscreen.eth_ignition_scan import build_embed_url, extract_ethereum_pair_addresses
from dexscreen.movers import rank_one_minute_movers
from dexscreen.pool_universe import FactorySpec, backfill_factory, enabled_factories
from dexscreen.rpc import EthereumRpcClient
from dexscreen.store import DexscreenStore

MOVER_PAIR_FETCH_WORKERS = 12
SNAPSHOT_DEBOT_FIELDS = (
    "kols",
    "kol_hold_count",
    "holder_count",
    "smart_wallet_count",
    "report_priority_score",
    "has_kol_holders",
    "debot_status",
    "debot_url",
)


def _metadata_from_snapshot(snapshot) -> PoolMetadata:
    return PoolMetadata(
        chain=snapshot.chain,
        dex=snapshot.dex,
        pool_address=snapshot.pool_address,
        base_token_address=snapshot.token_address,
        base_token_symbol=snapshot.symbol,
        base_token_name=snapshot.token_name,
        quote_token_address=snapshot.quote_token_address,
        pair_created_ts=snapshot.pair_created_ts,
        normalized_total_supply=snapshot.normalized_total_supply,
    )


def _snapshot_debot_rows(snapshots: list[LivePoolSnapshot]) -> list[dict]:
    return [
        {
            "pool_address": snapshot.pool_address,
            "token_address": snapshot.token_address,
            "symbol": snapshot.symbol,
            "token_name": snapshot.token_name,
        }
        for snapshot in snapshots
    ]


def _snapshot_debot_map(snapshots: list[LivePoolSnapshot]) -> dict[tuple[str, str], dict]:
    rows = enrich_rows_with_debot_kol(_snapshot_debot_rows(snapshots), chain="eth", token_key="token_address")
    return {
        (str(row.get("pool_address") or "").strip().lower(), str(row.get("token_address") or "").strip().lower()): dict(row)
        for row in rows
    }


def _snapshot_with_debot(snapshot: LivePoolSnapshot, *, source: str, debot_row: dict | None) -> LivePoolSnapshot:
    raw = dict(snapshot.raw or {})
    raw["source"] = str(source)
    if debot_row:
        for field in SNAPSHOT_DEBOT_FIELDS:
            raw[field] = debot_row.get(field)
    return replace(snapshot, raw=raw)


def _apply_snapshot_debot_to_rows(rows: list[dict], *, debot_map: dict[tuple[str, str], dict]) -> list[dict]:
    enriched_rows: list[dict] = []
    for row in rows:
        item = dict(row)
        key = (
            str(item.get("pool_address") or item.get("pair_address") or "").strip().lower(),
            str(item.get("token_address") or "").strip().lower(),
        )
        debot_row = debot_map.get(key)
        if debot_row:
            for field in SNAPSHOT_DEBOT_FIELDS:
                item[field] = debot_row.get(field)
        enriched_rows.append(item)
    return enriched_rows


def _insert_snapshot(store: DexscreenStore, snapshot, *, ts: int) -> None:
    store.insert_snapshot(
        pool_address=snapshot.pool_address,
        ts=ts,
        token_address=snapshot.token_address,
        symbol=snapshot.symbol,
        token_name=snapshot.token_name,
        price_usd=snapshot.price_usd,
        market_cap_usd=snapshot.market_cap_usd,
        fdv_usd=snapshot.fdv_usd,
        liquidity_usd=snapshot.liquidity_usd,
        volume_m5_usd=snapshot.volume_m5_usd,
        volume_h1_usd=snapshot.volume_h1_usd,
        price_change_m5_pct=snapshot.price_change_m5_pct,
        price_change_h1_pct=snapshot.price_change_h1_pct,
        tx_buys_m5=snapshot.tx_buys_m5,
        tx_sells_m5=snapshot.tx_sells_m5,
        normalized_total_supply=snapshot.normalized_total_supply,
        raw=snapshot.raw,
    )


def mover_to_dict(mover: OneMinuteMover) -> dict:
    return {
        "chain": mover.chain,
        "dex": mover.dex,
        "pool_address": mover.pool_address,
        "token_address": mover.token_address,
        "symbol": mover.symbol,
        "token_name": mover.token_name,
        "pair_created_ts": mover.pair_created_ts,
        "current_ts": mover.current_ts,
        "previous_ts": mover.previous_ts,
        "current_price_usd": mover.current_price_usd,
        "previous_price_usd": mover.previous_price_usd,
        "one_minute_diff_pct": mover.one_minute_diff_pct,
        "market_cap_usd": mover.market_cap_usd,
        "liquidity_usd": mover.liquidity_usd,
        "volume_m5_usd": mover.volume_m5_usd,
        "tx_buys_m5": mover.tx_buys_m5,
        "tx_sells_m5": mover.tx_sells_m5,
    }


def emit_movers_console(movers: list[dict]) -> None:
    for index, row in enumerate(movers, start=1):
        print(
            f"[1m_movers] #{index} {row['symbol']} {row['pool_address']} "
            f"1m_diff={row['one_minute_diff_pct']:.2f}% "
            f"price=${row['current_price_usd']:.10f} liq=${(row.get('liquidity_usd') or 0):,.0f} "
            f"kol_hold={int(row.get('kol_hold_count') or 0)} kols={int(row.get('kols') or 0)}"
        )


def write_movers_output(path: Path, movers: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": int(time.time()),
        "count": len(movers),
        "movers": movers,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def bootstrap_universe(config: DexscreenConfig, store: DexscreenStore, rpc: EthereumRpcClient) -> int:
    total_inserted = 0
    for spec in enabled_factories(
        enable_uniswap_v2=config.enable_uniswap_v2,
        enable_uniswap_v3=config.enable_uniswap_v3,
        enable_sushiswap_v2=config.enable_sushiswap_v2,
    ):
        total_inserted += backfill_factory(
            rpc=rpc,
            store=store,
            spec=spec,
            chunk_size=config.block_chunk_size,
        )
    return total_inserted


def _active_pool_addresses_for_new_blocks(
    *,
    rpc: EthereumRpcClient,
    store: DexscreenStore,
    specs: list[FactorySpec],
    from_block: int,
    to_block: int,
) -> set[str]:
    pool_addresses: set[str] = set()
    for spec in specs:
        logs = rpc.get_logs(
            from_block=from_block,
            to_block=to_block,
            topics=[spec.swap_topic],
        )
        for log in logs:
            address = str(log["address"]).lower()
            if store.pool_exists(address):
                pool_addresses.add(address)
    return pool_addresses


def poll_once(config: DexscreenConfig, *, bootstrap: bool = False) -> list[dict]:
    store = DexscreenStore(config.db_path)
    rpc = EthereumRpcClient(config.rpc_url)
    api = MarketApiClient()
    detector = OldCoinRevivalDetector(config.old_coin_revival)
    if bootstrap:
        bootstrap_universe(config, store, rpc)

    latest_block = rpc.block_number()
    last_seen_raw = store.get_state("runtime:last_seen_block")
    last_seen = int(last_seen_raw) if last_seen_raw is not None else max(0, latest_block - 1)
    if last_seen >= latest_block:
        store.set_state("runtime:last_seen_block", str(latest_block))
        return []

    specs = enabled_factories(
        enable_uniswap_v2=config.enable_uniswap_v2,
        enable_uniswap_v3=config.enable_uniswap_v3,
        enable_sushiswap_v2=config.enable_sushiswap_v2,
    )
    touched = _active_pool_addresses_for_new_blocks(
        rpc=rpc,
        store=store,
        specs=specs,
        from_block=last_seen + 1,
        to_block=latest_block,
    )

    emitted: list[dict] = []
    now_ts = int(time.time())
    current_snapshots: list[LivePoolSnapshot] = []
    for pool_address in sorted(touched):
        snapshot = api.fetch_dexscreener_pair(chain="ethereum", pool_address=pool_address)
        if snapshot is None or snapshot.market_cap_usd is None or snapshot.normalized_total_supply is None:
            continue
        current_snapshots.append(snapshot)

    debot_map = _snapshot_debot_map(current_snapshots) if current_snapshots else {}
    for snapshot in current_snapshots:
        enriched_snapshot = _snapshot_with_debot(
            snapshot,
            source="runner_poll",
            debot_row=debot_map.get((snapshot.pool_address.lower(), snapshot.token_address.lower())),
        )
        _insert_snapshot(store, enriched_snapshot, ts=now_ts)

        alert = detector.ingest_snapshot(
            metadata=_metadata_from_snapshot(enriched_snapshot),
            ts=now_ts,
            price_usd=enriched_snapshot.price_usd,
            market_cap_usd=enriched_snapshot.market_cap_usd,
            liquidity_usd=enriched_snapshot.liquidity_usd,
            rolling_5m_volume_usd=enriched_snapshot.volume_m5_usd or 0.0,
            rolling_5m_return_pct=enriched_snapshot.price_change_m5_pct or 0.0,
        )
        if alert and store.should_emit_alert(
            detector=alert.detector,
            pool_address=alert.pool_address,
            trigger_ts=alert.trigger_ts,
            cooldown_seconds=config.poll_interval_seconds * 15,
        ):
            emit_console(alert)
            emit_jsonl(config.jsonl_path, alert)
            store.record_alert(
                detector=alert.detector,
                pool_address=alert.pool_address,
                token_address=alert.token_address,
                trigger_ts=alert.trigger_ts,
                market_cap_usd=alert.market_cap_usd,
                payload={
                    "symbol": alert.symbol,
                    "rolling_5m_volume_usd": alert.rolling_5m_volume_usd,
                    "rolling_5m_return_pct": alert.rolling_5m_return_pct,
                    "breakout_pct": alert.breakout_pct,
                },
            )
            emitted.append({"pool_address": alert.pool_address, "symbol": alert.symbol})

    store.set_state("runtime:last_seen_block", str(latest_block))
    return emitted


def _fetch_mover_candidate_snapshots(config: DexscreenConfig, api: MarketApiClient) -> list:
    session = api.session
    source_url = build_embed_url(min_m5_change=0.0, min_m5_buys=0)
    page = session.get(source_url, timeout=30)
    page.raise_for_status()
    pair_addresses = extract_ethereum_pair_addresses(page.text)[: config.movers_source_pair_limit]
    if not pair_addresses:
        return []
    snapshots = [None] * len(pair_addresses)
    worker_count = max(1, min(MOVER_PAIR_FETCH_WORKERS, len(pair_addresses)))
    with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="dexscreen-mover-pair") as executor:
        futures = {
            executor.submit(api.fetch_dexscreener_pair, chain="ethereum", pool_address=pair_address): index
            for index, pair_address in enumerate(pair_addresses)
        }
        for future in as_completed(futures):
            snapshots[futures[future]] = future.result()
    return [snapshot for snapshot in snapshots if snapshot is not None]


def poll_movers_once(config: DexscreenConfig) -> list[dict]:
    store = DexscreenStore(config.db_path)
    api = MarketApiClient()
    now_ts = int(time.time())
    current_snapshots = _fetch_mover_candidate_snapshots(config, api)
    debot_map = _snapshot_debot_map(current_snapshots) if current_snapshots else {}
    for snapshot in current_snapshots:
        enriched_snapshot = _snapshot_with_debot(
            snapshot,
            source="movers_poll",
            debot_row=debot_map.get((snapshot.pool_address.lower(), snapshot.token_address.lower())),
        )
        _insert_snapshot(store, enriched_snapshot, ts=now_ts)

    movers = rank_one_minute_movers(
        current_snapshots=current_snapshots,
        store=store,
        current_ts=now_ts,
        lookback_seconds=config.movers_lookback_seconds,
        age_tolerance_seconds=config.movers_age_tolerance_seconds,
        top_k=config.movers_top_k,
        min_liquidity_usd=config.movers_min_liquidity_usd,
        min_volume_m5_usd=config.movers_min_volume_m5_usd,
        min_market_cap_usd=config.movers_min_market_cap_usd,
        max_market_cap_usd=config.movers_max_market_cap_usd,
        min_diff_pct=config.movers_min_diff_pct,
    )
    rows = [mover_to_dict(mover) for mover in movers]
    rows = _apply_snapshot_debot_to_rows(rows, debot_map=debot_map)
    rows = sorted(
        rows,
        key=lambda row: kol_priority_tuple(row) + (-float(row.get("one_minute_diff_pct") or 0.0),),
    )
    emit_movers_console(rows)
    write_movers_output(config.movers_output_path, rows)
    return rows


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="dexscreen ETH old-coin revival monitor")
    parser.add_argument("--config", default="dexscreen/config.example.json")
    parser.add_argument("--bootstrap", action="store_true", help="backfill pool universe before polling")
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument("--movers", action="store_true", help="run ETH 1m movers mode instead of old-coin revival")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    config = DexscreenConfig.from_file(args.config)
    if args.once:
        if args.movers:
            poll_movers_once(config)
        else:
            poll_once(config, bootstrap=args.bootstrap)
        return
    while True:
        started_at = time.time()
        try:
            if args.movers:
                poll_movers_once(config)
            else:
                poll_once(config, bootstrap=args.bootstrap)
        finally:
            elapsed = time.time() - started_at
            time.sleep(max(0.0, float(config.poll_interval_seconds) - elapsed))


if __name__ == "__main__":
    main()
