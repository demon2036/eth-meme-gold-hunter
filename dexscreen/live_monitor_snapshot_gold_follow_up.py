from __future__ import annotations

import os
from typing import Any


SNAPSHOT_GOLD_FOLLOW_UP_GATE = "SNAPSHOT_GOLD_FOLLOW_UP"
SNAPSHOT_GOLD_FOLLOW_UP_LOOKBACK_SEC = int(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_LOOKBACK_SEC", "43200")
)
SNAPSHOT_GOLD_FOLLOW_UP_MAX_REFERENCE_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MAX_REFERENCE_MARKET_CAP", "100000")
)
SNAPSHOT_GOLD_FOLLOW_UP_MAX_CURRENT_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MAX_CURRENT_MARKET_CAP", "150000")
)
SNAPSHOT_GOLD_FOLLOW_UP_MAX_MULTIPLE_FROM_REFERENCE = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MAX_MULTIPLE_FROM_REFERENCE", "1.5")
)
SNAPSHOT_GOLD_FOLLOW_UP_MAX_PEAK_RATIO = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MAX_PEAK_RATIO", "0.45")
)
SNAPSHOT_GOLD_FOLLOW_UP_MIN_HOLDERS = int(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MIN_HOLDERS", "150")
)
SNAPSHOT_GOLD_FOLLOW_UP_MIN_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MIN_LIQUIDITY", "20000")
)
SNAPSHOT_GOLD_FOLLOW_UP_MIN_M5_BUYS = int(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MIN_M5_BUYS", "4")
)
SNAPSHOT_GOLD_FOLLOW_UP_MIN_H1_CHANGE = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MIN_H1_CHANGE", "120")
)
SNAPSHOT_GOLD_FOLLOW_UP_MIN_H6_CHANGE = float(
    os.environ.get("DEXSCREEN_SNAPSHOT_GOLD_FOLLOW_UP_MIN_H6_CHANGE", "180")
)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _address(row: dict[str, Any] | None, *keys: str) -> str:
    if not isinstance(row, dict):
        return ""
    for key in keys:
        value = str(row.get(key) or "").strip().lower()
        if value:
            return value
    return ""


def snapshot_gold_follow_up_gate(row: dict[str, Any], achiever: dict[str, Any] | None) -> dict[str, Any]:
    if not achiever:
        return {}
    if str(achiever.get("source") or "") != "snapshot_scan":
        return {}
    if str(achiever.get("coverage_status") or "") != "FN":
        return {}
    if _address(row, "pair_address", "pair", "pool_address") != _address(achiever, "pair_address"):
        return {}
    if _address(row, "token_address") != _address(achiever, "token_address"):
        return {}

    reference_mc = _safe_float(achiever.get("reference_mc"))
    current_mc = _safe_float(row.get("market_cap_usd"))
    peak_mc = max(_safe_float(achiever.get("peak_mc_1h")), _safe_float(achiever.get("peak_mc_6h")))
    if reference_mc <= 0 or reference_mc > SNAPSHOT_GOLD_FOLLOW_UP_MAX_REFERENCE_MARKET_CAP:
        return {}
    if current_mc <= 0 or current_mc > SNAPSHOT_GOLD_FOLLOW_UP_MAX_CURRENT_MARKET_CAP:
        return {}
    if peak_mc <= 0:
        return {}
    if current_mc / reference_mc > SNAPSHOT_GOLD_FOLLOW_UP_MAX_MULTIPLE_FROM_REFERENCE:
        return {}
    if current_mc / peak_mc > SNAPSHOT_GOLD_FOLLOW_UP_MAX_PEAK_RATIO:
        return {}
    if _safe_int(row.get("holder_count")) < SNAPSHOT_GOLD_FOLLOW_UP_MIN_HOLDERS:
        return {}
    if _safe_float(row.get("liquidity_usd")) < SNAPSHOT_GOLD_FOLLOW_UP_MIN_LIQUIDITY:
        return {}
    if _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) < SNAPSHOT_GOLD_FOLLOW_UP_MIN_M5_BUYS:
        return {}

    h1_change = _safe_float(row.get("h1_change_pct"))
    h6_change = _safe_float(row.get("h6_change_pct"))
    if h1_change < SNAPSHOT_GOLD_FOLLOW_UP_MIN_H1_CHANGE and h6_change < SNAPSHOT_GOLD_FOLLOW_UP_MIN_H6_CHANGE:
        return {}

    return {
        "gate_logic": "snapshot_gold_uncovered_still_tradeable_continuation",
        "snapshot_gold_reference_ts": _safe_int(achiever.get("reference_ts")),
        "snapshot_gold_reference_mc": reference_mc,
        "snapshot_gold_hit_ts": _safe_int(achiever.get("hit_ts")),
        "snapshot_gold_peak_market_cap_usd": peak_mc,
        "current_market_cap_usd": current_mc,
        "multiple_from_reference": round(current_mc / reference_mc, 6),
        "current_vs_peak_ratio": round(current_mc / peak_mc, 6),
        "observed_holder_count": _safe_int(row.get("holder_count")),
        "observed_liquidity_usd": _safe_float(row.get("liquidity_usd")),
        "observed_m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_h1_change_pct": h1_change,
        "observed_h6_change_pct": h6_change,
    }


def apply_snapshot_gold_follow_up_promotion(row: dict[str, Any], achiever: dict[str, Any] | None) -> bool:
    gate = snapshot_gold_follow_up_gate(row, achiever)
    if not gate:
        return False
    hits: list[str] = []
    for value in row.get("report_gate_hits") or []:
        hit = str(value or "").strip()
        if hit and hit not in hits:
            hits.append(hit)
    for gate_name in (SNAPSHOT_GOLD_FOLLOW_UP_GATE, "ENTER_100"):
        if gate_name not in hits:
            hits.append(gate_name)
    row["report_gate_hits"] = hits
    row["report_eligible"] = True
    row["alert_eligible"] = True
    row["alert_action"] = "ENTER_100"
    row["report_gate_source"] = "ENTER_100"
    row["report_gate"] = gate
    row["snapshot_gold_follow_up_reason"] = gate["gate_logic"]
    row["snapshot_gold_reference_ts"] = gate["snapshot_gold_reference_ts"]
    row["snapshot_gold_reference_mc"] = gate["snapshot_gold_reference_mc"]
    row["snapshot_gold_hit_ts"] = gate["snapshot_gold_hit_ts"]
    row["snapshot_gold_peak_market_cap_usd"] = gate["snapshot_gold_peak_market_cap_usd"]
    row.pop("forward_audit_action", None)
    row.pop("forward_audit_reason", None)
    return True
