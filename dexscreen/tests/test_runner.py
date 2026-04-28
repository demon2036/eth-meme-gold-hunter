from __future__ import annotations

import threading
from pathlib import Path

from dexscreen.config import DexscreenConfig
from dexscreen.detectors.old_coin_revival import OldCoinRevivalConfig
from dexscreen.models import LivePoolSnapshot, OneMinuteMover
from dexscreen import runner


def test_fetch_mover_candidate_snapshots_fetches_pairs_concurrently(monkeypatch) -> None:
    pair_addresses = ["0xpool-a", "0xpool-b", "0xpool-c", "0xpool-d"]
    barrier = threading.Barrier(len(pair_addresses))

    class FakeResponse:
        text = "fake"

        def raise_for_status(self) -> None:
            return None

    class FakeSession:
        def get(self, url: str, timeout: int):
            return FakeResponse()

    class FakeApi:
        session = FakeSession()

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str) -> LivePoolSnapshot | None:
            barrier.wait(timeout=1.0)
            return LivePoolSnapshot(
                chain=chain,
                dex="uniswap",
                pool_address=pool_address,
                token_address=f"0xtoken-{pool_address[-1]}",
                symbol=pool_address[-1].upper(),
                token_name=pool_address,
                quote_token_address="0xweth",
                pair_created_ts=1,
                price_usd=1.0,
                market_cap_usd=100_000.0,
                fdv_usd=100_000.0,
                liquidity_usd=10_000.0,
                volume_m5_usd=1_000.0,
                volume_h1_usd=10_000.0,
                price_change_m5_pct=1.0,
                price_change_h1_pct=1.0,
                tx_buys_m5=1,
                tx_sells_m5=1,
                normalized_total_supply=100_000.0,
                raw={},
            )

    monkeypatch.setattr(runner, "build_embed_url", lambda min_m5_change, min_m5_buys: "https://dex/embed")
    monkeypatch.setattr(runner, "extract_ethereum_pair_addresses", lambda _html: pair_addresses)

    config = DexscreenConfig(
        rpc_url="https://cloudflare-eth.com",
        db_path=Path("unused.db"),
        jsonl_path=Path("unused.jsonl"),
        movers_source_pair_limit=len(pair_addresses),
    )
    snapshots = runner._fetch_mover_candidate_snapshots(config, FakeApi())

    assert [snapshot.pool_address for snapshot in snapshots] == pair_addresses


def test_poll_once_first_run_scans_latest_block_and_persists_state(monkeypatch, tmp_path: Path) -> None:
    config = DexscreenConfig(
        rpc_url="https://cloudflare-eth.com",
        db_path=tmp_path / "dexscreen.db",
        jsonl_path=tmp_path / "alerts.jsonl",
        poll_interval_seconds=60,
        old_coin_revival=OldCoinRevivalConfig(),
    )
    calls: dict[str, object] = {}

    class FakeStore:
        def __init__(self) -> None:
            self.state: dict[str, str] = {}

        def get_state(self, key: str) -> str | None:
            return self.state.get(key)

        def set_state(self, key: str, value: str) -> None:
            self.state[key] = value

        def pool_exists(self, pool_address: str) -> bool:
            return pool_address.lower() == "0xpool"

        def insert_snapshot(self, **kwargs) -> None:
            calls["snapshot"] = kwargs

        def should_emit_alert(self, **kwargs) -> bool:
            return True

        def record_alert(self, **kwargs) -> None:
            calls["alert"] = kwargs

    store = FakeStore()

    class FakeRpc:
        def __init__(self, rpc_url: str) -> None:
            self.rpc_url = rpc_url

        def block_number(self) -> int:
            return 100

        def get_logs(self, *, from_block: int, to_block: int, address=None, topics=None):
            calls["log_range"] = (from_block, to_block)
            return [{"address": "0xpool"}]

    class FakeApi:
        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str) -> LivePoolSnapshot | None:
            return LivePoolSnapshot(
                chain="ethereum",
                dex="uniswap",
                pool_address="0xpool",
                token_address="0xtoken",
                symbol="MJ",
                token_name="Michael Jackson",
                quote_token_address="0xweth",
                pair_created_ts=1_698_917_459,
                price_usd=0.000154951555422102,
                market_cap_usd=154_951.55542210198,
                fdv_usd=154_951.55542210198,
                liquidity_usd=10_000.0,
                volume_m5_usd=34_455.07,
                volume_h1_usd=60_000.0,
                price_change_m5_pct=71.46,
                price_change_h1_pct=75.0,
                tx_buys_m5=12,
                tx_sells_m5=4,
                normalized_total_supply=1_000_000_000.0,
                raw={},
            )

    class FakeDetector:
        def __init__(self, config: OldCoinRevivalConfig) -> None:
            self.config = config

        def ingest_snapshot(self, **kwargs):
            return None

    class FakeFactorySpec:
        swap_topic = "0xtopic"

    monkeypatch.setattr(runner, "DexscreenStore", lambda db_path: store)
    monkeypatch.setattr(runner, "EthereumRpcClient", FakeRpc)
    monkeypatch.setattr(runner, "MarketApiClient", FakeApi)
    monkeypatch.setattr(runner, "OldCoinRevivalDetector", FakeDetector)
    monkeypatch.setattr(
        runner,
        "enrich_rows_with_debot_kol",
        lambda rows, **kwargs: [{**dict(rows[0]), "holder_count": 321, "debot_status": "ok", "debot_url": "https://app.debot.ai/token/eth/0xtoken"}],
    )
    monkeypatch.setattr(
        runner,
        "enabled_factories",
        lambda **kwargs: [FakeFactorySpec()],
    )

    emitted = runner.poll_once(config)

    assert emitted == []
    assert calls["log_range"] == (100, 100)
    assert store.state["runtime:last_seen_block"] == "100"
    assert "snapshot" in calls
    assert calls["snapshot"]["raw"]["source"] == "runner_poll"
    assert calls["snapshot"]["raw"]["holder_count"] == 321
    assert calls["snapshot"]["raw"]["debot_status"] == "ok"


def test_poll_movers_once_ranks_self_calculated_one_minute_diff(monkeypatch, tmp_path: Path) -> None:
    config = DexscreenConfig(
        rpc_url="https://cloudflare-eth.com",
        db_path=tmp_path / "dexscreen.db",
        jsonl_path=tmp_path / "alerts.jsonl",
        movers_output_path=tmp_path / "movers.json",
        poll_interval_seconds=60,
        old_coin_revival=OldCoinRevivalConfig(),
    )
    calls: dict[str, object] = {}

    class FakeStore:
        def insert_snapshot(self, **kwargs) -> None:
            calls.setdefault("snapshots", []).append(kwargs)

        def find_latest_snapshot_in_window(self, *, pool_address: str, min_ts: int, max_ts: int):
            mapping = {
                "0xpool-a": {"ts": 940, "price_usd": 1.0},
                "0xpool-b": {"ts": 941, "price_usd": 2.0},
            }
            return mapping.get(pool_address)

    snapshots = [
        LivePoolSnapshot(
            chain="ethereum",
            dex="uniswap",
            pool_address="0xpool-a",
            token_address="0xtoken-a",
            symbol="AAA",
            token_name="Alpha",
            quote_token_address="0xweth",
            pair_created_ts=1_700_000_000,
            price_usd=1.5,
            market_cap_usd=1_500_000.0,
            fdv_usd=1_500_000.0,
            liquidity_usd=100_000.0,
            volume_m5_usd=40_000.0,
            volume_h1_usd=100_000.0,
            price_change_m5_pct=10.0,
            price_change_h1_pct=20.0,
            tx_buys_m5=10,
            tx_sells_m5=2,
            normalized_total_supply=1_000_000.0,
            raw={},
        ),
        LivePoolSnapshot(
            chain="ethereum",
            dex="uniswap",
            pool_address="0xpool-b",
            token_address="0xtoken-b",
            symbol="BBB",
            token_name="Beta",
            quote_token_address="0xweth",
            pair_created_ts=1_700_000_100,
            price_usd=2.2,
            market_cap_usd=2_200_000.0,
            fdv_usd=2_200_000.0,
            liquidity_usd=80_000.0,
            volume_m5_usd=30_000.0,
            volume_h1_usd=90_000.0,
            price_change_m5_pct=8.0,
            price_change_h1_pct=18.0,
            tx_buys_m5=8,
            tx_sells_m5=3,
            normalized_total_supply=1_000_000.0,
            raw={},
        ),
    ]

    monkeypatch.setattr(runner, "DexscreenStore", lambda db_path: FakeStore())
    monkeypatch.setattr(runner, "_fetch_mover_candidate_snapshots", lambda config, api: snapshots)
    monkeypatch.setattr(runner, "MarketApiClient", lambda: object())
    monkeypatch.setattr(runner, "enrich_rows_with_debot_kol", lambda rows, **kwargs: rows)
    monkeypatch.setattr(runner.time, "time", lambda: 1000)
    monkeypatch.setattr(runner, "write_movers_output", lambda path, movers: calls.setdefault("movers_written", list(movers)))

    movers = runner.poll_movers_once(config)

    assert [row["symbol"] for row in movers] == ["AAA", "BBB"]
    assert round(movers[0]["one_minute_diff_pct"], 2) == 50.0
    assert round(movers[1]["one_minute_diff_pct"], 2) == 10.18
    assert len(calls["snapshots"]) == 2
    assert len(calls["movers_written"]) == 2


def test_poll_movers_once_prioritizes_rows_with_wallet_priority(monkeypatch, tmp_path: Path) -> None:
    config = DexscreenConfig(
        rpc_url="https://cloudflare-eth.com",
        db_path=tmp_path / "dexscreen.db",
        jsonl_path=tmp_path / "alerts.jsonl",
        movers_output_path=tmp_path / "movers.json",
        poll_interval_seconds=60,
        old_coin_revival=OldCoinRevivalConfig(),
    )

    class FakeStore:
        def insert_snapshot(self, **kwargs) -> None:
            return None

        def find_latest_snapshot_in_window(self, *, pool_address: str, min_ts: int, max_ts: int):
            mapping = {
                "0xpool-a": {"ts": 940, "price_usd": 1.0},
                "0xpool-b": {"ts": 941, "price_usd": 2.0},
            }
            return mapping.get(pool_address)

    snapshots = [
        LivePoolSnapshot(
            chain="ethereum", dex="uniswap", pool_address="0xpool-a", token_address="0xtoken-a", symbol="AAA", token_name="Alpha", quote_token_address="0xweth", pair_created_ts=1_700_000_000, price_usd=1.5, market_cap_usd=1_500_000.0, fdv_usd=1_500_000.0, liquidity_usd=100_000.0, volume_m5_usd=40_000.0, volume_h1_usd=100_000.0, price_change_m5_pct=10.0, price_change_h1_pct=20.0, tx_buys_m5=10, tx_sells_m5=2, normalized_total_supply=1_000_000.0, raw={}
        ),
        LivePoolSnapshot(
            chain="ethereum", dex="uniswap", pool_address="0xpool-b", token_address="0xtoken-b", symbol="BBB", token_name="Beta", quote_token_address="0xweth", pair_created_ts=1_700_000_100, price_usd=2.2, market_cap_usd=2_200_000.0, fdv_usd=2_200_000.0, liquidity_usd=80_000.0, volume_m5_usd=30_000.0, volume_h1_usd=90_000.0, price_change_m5_pct=8.0, price_change_h1_pct=18.0, tx_buys_m5=8, tx_sells_m5=3, normalized_total_supply=1_000_000.0, raw={}
        ),
    ]

    def fake_enrich(rows, **kwargs):
        out = []
        for row in rows:
            item = dict(row)
            wallet_priority = 7 if row["symbol"] == "BBB" else 0
            item.update({
                "kols": wallet_priority,
                "kol_hold_count": 0,
                "smart_wallet_count": 0,
                "report_priority_score": wallet_priority,
                "has_kol_holders": row["symbol"] == "BBB",
                "debot_status": "ok",
            })
            if row["symbol"] == "BBB":
                item["kol_hold_count"] = 1
            out.append(item)
        return out

    monkeypatch.setattr(runner, "DexscreenStore", lambda db_path: FakeStore())
    monkeypatch.setattr(runner, "_fetch_mover_candidate_snapshots", lambda config, api: snapshots)
    monkeypatch.setattr(runner, "MarketApiClient", lambda: object())
    monkeypatch.setattr(runner, "enrich_rows_with_debot_kol", fake_enrich)
    monkeypatch.setattr(runner.time, "time", lambda: 1000)
    monkeypatch.setattr(runner, "write_movers_output", lambda path, movers: None)

    movers = runner.poll_movers_once(config)

    assert [row["symbol"] for row in movers] == ["BBB", "AAA"]


def test_poll_movers_once_persists_snapshot_debot_holder_context(monkeypatch, tmp_path: Path) -> None:
    config = DexscreenConfig(
        rpc_url="https://cloudflare-eth.com",
        db_path=tmp_path / "dexscreen.db",
        jsonl_path=tmp_path / "alerts.jsonl",
        movers_output_path=tmp_path / "movers.json",
        poll_interval_seconds=60,
        old_coin_revival=OldCoinRevivalConfig(),
    )
    calls: dict[str, object] = {}

    class FakeStore:
        def insert_snapshot(self, **kwargs) -> None:
            calls.setdefault("snapshots", []).append(kwargs)

        def find_latest_snapshot_in_window(self, *, pool_address: str, min_ts: int, max_ts: int):
            return {"ts": 940, "price_usd": 1.0}

    snapshots = [
        LivePoolSnapshot(
            chain="ethereum",
            dex="uniswap",
            pool_address="0xpool-a",
            token_address="0xtoken-a",
            symbol="AAA",
            token_name="Alpha",
            quote_token_address="0xweth",
            pair_created_ts=1_700_000_000,
            price_usd=1.5,
            market_cap_usd=1_500_000.0,
            fdv_usd=1_500_000.0,
            liquidity_usd=100_000.0,
            volume_m5_usd=40_000.0,
            volume_h1_usd=100_000.0,
            price_change_m5_pct=10.0,
            price_change_h1_pct=20.0,
            tx_buys_m5=10,
            tx_sells_m5=2,
            normalized_total_supply=1_000_000.0,
            raw={"pairAddress": "0xpool-a"},
        ),
    ]

    def fake_enrich(rows, **kwargs):
        return [
            {
                **dict(rows[0]),
                "holder_count": 222,
                "kols": 7,
                "kol_hold_count": 1,
                "smart_wallet_count": 0,
                "report_priority_score": 7,
                "has_kol_holders": True,
                "debot_status": "ok",
                "debot_url": "https://app.debot.ai/token/eth/0xtoken-a",
            }
        ]

    monkeypatch.setattr(runner, "DexscreenStore", lambda db_path: FakeStore())
    monkeypatch.setattr(runner, "_fetch_mover_candidate_snapshots", lambda config, api: snapshots)
    monkeypatch.setattr(runner, "MarketApiClient", lambda: object())
    monkeypatch.setattr(runner, "enrich_rows_with_debot_kol", fake_enrich)
    monkeypatch.setattr(runner.time, "time", lambda: 1000)
    monkeypatch.setattr(runner, "write_movers_output", lambda path, movers: None)

    movers = runner.poll_movers_once(config)

    assert movers[0]["holder_count"] == 222
    assert calls["snapshots"][0]["raw"]["source"] == "movers_poll"
    assert calls["snapshots"][0]["raw"]["holder_count"] == 222
    assert calls["snapshots"][0]["raw"]["kols"] == 7
    assert calls["snapshots"][0]["raw"]["debot_url"] == "https://app.debot.ai/token/eth/0xtoken-a"
