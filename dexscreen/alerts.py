from __future__ import annotations

import json
from pathlib import Path

from dexscreen.models import OldCoinRevivalAlert


def emit_console(alert: OldCoinRevivalAlert) -> None:
    print(
        f"[{alert.detector}] {alert.symbol} {alert.pool_address} "
        f"mc=${alert.market_cap_usd:,.0f} 5m_vol=${alert.rolling_5m_volume_usd:,.0f} "
        f"5m_ret={alert.rolling_5m_return_pct:.1f}% breakout={alert.breakout_pct:.1f}%"
    )


def emit_jsonl(path: Path, alert: OldCoinRevivalAlert) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "detector": alert.detector,
        "chain": alert.chain,
        "dex": alert.dex,
        "pool_address": alert.pool_address,
        "token_address": alert.token_address,
        "symbol": alert.symbol,
        "token_name": alert.token_name,
        "trigger_ts": alert.trigger_ts,
        "price_usd": alert.price_usd,
        "market_cap_usd": alert.market_cap_usd,
        "liquidity_usd": alert.liquidity_usd,
        "rolling_5m_volume_usd": alert.rolling_5m_volume_usd,
        "rolling_5m_return_pct": alert.rolling_5m_return_pct,
        "breakout_pct": alert.breakout_pct,
        "pair_age_days": alert.pair_age_days,
        "payload": alert.payload,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
