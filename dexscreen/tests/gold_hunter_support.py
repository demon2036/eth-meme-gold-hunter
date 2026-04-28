import json
from pathlib import Path

from dexscreen.store import DexscreenStore


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def insert_snapshot(
    store: DexscreenStore,
    *,
    pool: str,
    token: str,
    ts: int,
    market_cap: float,
    holder_count: int = 120,
) -> None:
    store.insert_snapshot(
        pool_address=pool,
        ts=ts,
        token_address=token,
        symbol="MOON",
        token_name="Moon",
        price_usd=0.001,
        market_cap_usd=market_cap,
        fdv_usd=market_cap,
        liquidity_usd=12_000.0,
        volume_m5_usd=2_000.0,
        volume_h1_usd=8_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=180.0,
        price_change_h6_pct=240.0,
        tx_buys_m5=9,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": holder_count},
    )
