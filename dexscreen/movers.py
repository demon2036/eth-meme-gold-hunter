from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import pow

from dexscreen.models import LivePoolSnapshot, OneMinuteMover


def compute_percent_diff(*, current_price_usd: float, previous_price_usd: float, elapsed_seconds: int) -> float:
    if previous_price_usd <= 0:
        raise ValueError("previous_price_usd must be > 0")
    if elapsed_seconds <= 0:
        raise ValueError("elapsed_seconds must be > 0")
    ratio = float(current_price_usd) / float(previous_price_usd)
    return (pow(ratio, 60.0 / float(elapsed_seconds)) - 1.0) * 100.0


def build_one_minute_mover(
    *,
    current: LivePoolSnapshot,
    current_ts: int,
    previous_snapshot: Mapping[str, object] | None,
) -> OneMinuteMover | None:
    if not previous_snapshot:
        return None
    previous_price_usd = float(previous_snapshot["price_usd"])
    if previous_price_usd <= 0:
        return None
    previous_ts = int(previous_snapshot["ts"])
    elapsed_seconds = int(current_ts) - previous_ts
    if elapsed_seconds <= 0:
        return None
    return OneMinuteMover(
        chain=current.chain,
        dex=current.dex,
        pool_address=current.pool_address,
        token_address=current.token_address,
        symbol=current.symbol,
        token_name=current.token_name,
        pair_created_ts=current.pair_created_ts,
        current_ts=int(current_ts),
        previous_ts=previous_ts,
        current_price_usd=float(current.price_usd),
        previous_price_usd=previous_price_usd,
        one_minute_diff_pct=compute_percent_diff(
            current_price_usd=current.price_usd,
            previous_price_usd=previous_price_usd,
            elapsed_seconds=elapsed_seconds,
        ),
        market_cap_usd=current.market_cap_usd,
        liquidity_usd=current.liquidity_usd,
        volume_m5_usd=current.volume_m5_usd,
        tx_buys_m5=current.tx_buys_m5,
        tx_sells_m5=current.tx_sells_m5,
        raw=dict(current.raw or {}),
    )


def rank_one_minute_movers(
    *,
    current_snapshots: Sequence[LivePoolSnapshot],
    store,
    current_ts: int,
    lookback_seconds: int,
    age_tolerance_seconds: int,
    top_k: int,
    min_liquidity_usd: float = 0.0,
    min_volume_m5_usd: float = 0.0,
    min_market_cap_usd: float = 0.0,
    max_market_cap_usd: float | None = None,
    min_diff_pct: float = 0.0,
) -> list[OneMinuteMover]:
    min_ts = int(current_ts) - int(lookback_seconds) - int(age_tolerance_seconds)
    max_ts = int(current_ts) - max(1, int(lookback_seconds) - int(age_tolerance_seconds))
    movers: list[OneMinuteMover] = []
    for snapshot in current_snapshots:
        if float(snapshot.liquidity_usd or 0.0) < float(min_liquidity_usd):
            continue
        if float(snapshot.volume_m5_usd or 0.0) < float(min_volume_m5_usd):
            continue
        market_cap = float(snapshot.market_cap_usd or 0.0)
        if market_cap < float(min_market_cap_usd):
            continue
        if max_market_cap_usd is not None and market_cap > float(max_market_cap_usd):
            continue

        previous = store.find_latest_snapshot_in_window(
            pool_address=snapshot.pool_address,
            min_ts=min_ts,
            max_ts=max_ts,
        )
        mover = build_one_minute_mover(
            current=snapshot,
            current_ts=current_ts,
            previous_snapshot=previous,
        )
        if mover is None or mover.one_minute_diff_pct < float(min_diff_pct):
            continue
        movers.append(mover)
    return sorted(movers, key=lambda row: row.one_minute_diff_pct, reverse=True)[: int(top_k)]
