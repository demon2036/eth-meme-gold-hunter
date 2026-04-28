from __future__ import annotations

import os
from typing import Any


MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_ENTER_100_MIN_LIQUIDITY", "5000"))
MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_LATE_GOLD_WATCH_MIN_MARKET_CAP", "100000"))
MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_CONTINUATION_MAX_MARKET_CAP", "250000"))
MIN_CHANGE_PCT = float(os.environ.get("DEXSCREEN_ENTER_100_CONTINUATION_MIN_CHANGE", "300"))
MIN_HOLDERS_EXCLUSIVE = int(os.environ.get("DEXSCREEN_GOLD_DOG_MIN_HOLDERS", "100"))
SUB100K_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_MARKET_CAP", "40000"))
SUB100K_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MAX_MARKET_CAP", "100000"))
SUB100K_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_LIQUIDITY", "15000"))
SUB100K_MIN_CHANGE_PCT = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_CHANGE", "100"))
SUB100K_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_M5_BUYS", "8"))


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    if value in (None, ""):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _gate_hits(row: dict[str, Any]) -> set[str]:
    hits = {str(value or "").strip() for value in row.get("report_gate_hits") or []}
    hits.update(str(value or "").strip() for value in row.get("source_tags") or [])
    return {value for value in hits if value}


def enter_100_continuation_gate_settings() -> dict[str, Any]:
    return {
        "continuation_market_cap_usd_min": MIN_MARKET_CAP,
        "continuation_market_cap_usd_max": MAX_MARKET_CAP,
        "continuation_h1_or_h6_change_pct_min": MIN_CHANGE_PCT,
        "sub100k_bridge_market_cap_usd_min": SUB100K_MIN_MARKET_CAP,
        "sub100k_bridge_market_cap_usd_max_exclusive": SUB100K_MAX_MARKET_CAP,
        "sub100k_bridge_liquidity_usd_min": SUB100K_MIN_LIQUIDITY,
        "sub100k_bridge_h1_or_h6_change_pct_min": SUB100K_MIN_CHANGE_PCT,
        "sub100k_bridge_m5_buys_min": SUB100K_MIN_M5_BUYS,
    }


def row_passes_enter_100_sub100k_bridge_gate(row: dict[str, Any]) -> bool:
    hits = _gate_hits(row)
    market_cap = _safe_float(row.get("market_cap_usd"))
    return (
        ("dex_rank_h1" in hits or "dex_rank_h6" in hits)
        and _safe_float(row.get("liquidity_usd")) >= SUB100K_MIN_LIQUIDITY
        and row.get("holder_count") not in (None, "")
        and _safe_int(row.get("holder_count")) > MIN_HOLDERS_EXCLUSIVE
        and SUB100K_MIN_MARKET_CAP <= market_cap < SUB100K_MAX_MARKET_CAP
        and max(_safe_float(row.get("h1_change_pct")), _safe_float(row.get("h6_change_pct"))) >= SUB100K_MIN_CHANGE_PCT
        and _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= SUB100K_MIN_M5_BUYS
    )


def row_passes_enter_100_continuation_gate(row: dict[str, Any]) -> bool:
    if row_passes_enter_100_sub100k_bridge_gate(row):
        return True
    hits = _gate_hits(row)
    market_cap = _safe_float(row.get("market_cap_usd"))
    return (
        ("dex_rank_h1" in hits or "dex_rank_h6" in hits)
        and _safe_float(row.get("liquidity_usd")) >= MIN_LIQUIDITY
        and row.get("holder_count") not in (None, "")
        and _safe_int(row.get("holder_count")) > MIN_HOLDERS_EXCLUSIVE
        and MIN_MARKET_CAP <= market_cap <= MAX_MARKET_CAP
        and max(_safe_float(row.get("h1_change_pct")), _safe_float(row.get("h6_change_pct"))) >= MIN_CHANGE_PCT
    )
