from __future__ import annotations

import os
from typing import Any


LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP_GATE = "LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP"
LATE_PRE100_LIVE_CONTEXT_LOOKBACK_SEC = int(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_LOOKBACK_SEC", "21600")
)
LATE_PRE100_LIVE_CONTEXT_MAX_REFERENCE_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MAX_REFERENCE_MARKET_CAP", "75000")
)
LATE_PRE100_LIVE_CONTEXT_MAX_CURRENT_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MAX_CURRENT_MARKET_CAP", "80000")
)
LATE_PRE100_LIVE_CONTEXT_MAX_MULTIPLE_FROM_REFERENCE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MAX_MULTIPLE_FROM_REFERENCE", "1.5")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_HOLDERS = int(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_HOLDERS", "150")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_LIQUIDITY", "8000")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_BUYS = int(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_BUYS", "4")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_CHANGE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_CHANGE", "80")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H1_CHANGE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H1_CHANGE", "60")
)
LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H6_CHANGE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H6_CHANGE", "80")
)
LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_HOLDERS = int(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_HOLDERS", "150")
)
LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_LIQUIDITY", "8000")
)
LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_M5_BUYS = int(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_M5_BUYS", "4")
)
LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_CONTINUATION_CHANGE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_CONTINUATION_CHANGE", "140")
)
LATE_PRE100_LIVE_CONTEXT_MIN_LATE_CHANGE = float(
    os.environ.get("DEXSCREEN_LATE_PRE100_LIVE_CONTEXT_MIN_LATE_CHANGE", "100")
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


def _max_change_pct(row: dict[str, Any] | None) -> float:
    row = row if isinstance(row, dict) else {}
    return max(
        _safe_float(row.get("m5_change_pct")),
        _safe_float(row.get("h1_change_pct")),
        _safe_float(row.get("h6_change_pct")),
    )


def _gate_hits(row: dict[str, Any] | None) -> list[str]:
    row = row if isinstance(row, dict) else {}
    hits: list[str] = []
    for value in row.get("report_gate_hits") or []:
        gate = str(value or "").strip()
        if gate and gate not in hits:
            hits.append(gate)
    primary = str(row.get("report_gate_source") or "").strip()
    if primary and primary not in hits:
        hits.append(primary)
    return hits


def late_pre100_live_context_follow_up_gate(row: dict[str, Any], reference_snapshot: dict[str, Any] | None) -> dict[str, Any]:
    if not reference_snapshot:
        return {}
    if _address(row, "pair_address", "pair", "pool_address") != _address(reference_snapshot, "pair_address", "pair", "pool_address"):
        return {}
    if _address(row, "token_address") != _address(reference_snapshot, "token_address"):
        return {}
    if str(row.get("alert_action") or "").strip() != "LATE_GOLD_WATCH" and "LATE_GOLD_WATCH" not in _gate_hits(row):
        return {}

    reference_mc = _safe_float(reference_snapshot.get("market_cap_usd"))
    current_mc = _safe_float(row.get("market_cap_usd"))
    if reference_mc <= 0 or reference_mc > LATE_PRE100_LIVE_CONTEXT_MAX_REFERENCE_MARKET_CAP:
        return {}
    if current_mc < reference_mc or current_mc <= 0 or current_mc > LATE_PRE100_LIVE_CONTEXT_MAX_CURRENT_MARKET_CAP:
        return {}
    if current_mc / reference_mc > LATE_PRE100_LIVE_CONTEXT_MAX_MULTIPLE_FROM_REFERENCE:
        return {}

    if _safe_int(reference_snapshot.get("holder_count")) < LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_HOLDERS:
        return {}
    if _safe_float(reference_snapshot.get("liquidity_usd")) < LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_LIQUIDITY:
        return {}
    if _safe_int(reference_snapshot.get("m5_buys") or reference_snapshot.get("tx_buys_m5")) < LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_BUYS:
        return {}

    reference_momentum_ok = (
        _safe_float(reference_snapshot.get("m5_change_pct")) >= LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_M5_CHANGE
        or _safe_float(reference_snapshot.get("h1_change_pct")) >= LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H1_CHANGE
        or _safe_float(reference_snapshot.get("h6_change_pct")) >= LATE_PRE100_LIVE_CONTEXT_MIN_REFERENCE_H6_CHANGE
    )
    if not reference_momentum_ok:
        return {}
    if _max_change_pct(reference_snapshot) >= LATE_PRE100_LIVE_CONTEXT_MIN_LATE_CHANGE:
        return {}

    if _safe_int(row.get("holder_count")) < LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_HOLDERS:
        return {}
    if _safe_float(row.get("liquidity_usd")) < LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_LIQUIDITY:
        return {}
    current_max_change = _max_change_pct(row)
    if current_max_change < LATE_PRE100_LIVE_CONTEXT_MIN_LATE_CHANGE:
        return {}

    current_momentum_ok = (
        _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_M5_BUYS
        or current_max_change >= LATE_PRE100_LIVE_CONTEXT_MIN_CURRENT_CONTINUATION_CHANGE
    )
    if not current_momentum_ok:
        return {}

    return {
        "gate_logic": "late_gold_watch_with_pre100_live_context_still_tradeable",
        "late_pre100_reference_ts": _safe_int(reference_snapshot.get("ts") or reference_snapshot.get("reference_ts")),
        "late_pre100_reference_mc": reference_mc,
        "late_pre100_reference_holder_count": _safe_int(reference_snapshot.get("holder_count")),
        "late_pre100_reference_liquidity_usd": _safe_float(reference_snapshot.get("liquidity_usd")),
        "current_market_cap_usd": current_mc,
        "multiple_from_reference": round(current_mc / reference_mc, 6),
        "observed_holder_count": _safe_int(row.get("holder_count")),
        "observed_liquidity_usd": _safe_float(row.get("liquidity_usd")),
        "observed_m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_m5_change_pct": _safe_float(row.get("m5_change_pct")),
        "observed_h1_change_pct": _safe_float(row.get("h1_change_pct")),
        "observed_h6_change_pct": _safe_float(row.get("h6_change_pct")),
    }


def apply_late_pre100_live_context_follow_up_promotion(row: dict[str, Any], reference_snapshot: dict[str, Any] | None) -> bool:
    gate = late_pre100_live_context_follow_up_gate(row, reference_snapshot)
    if not gate:
        return False
    hits = _gate_hits(row)
    for gate_name in (LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP_GATE, "ENTER_100"):
        if gate_name not in hits:
            hits.append(gate_name)
    row["report_gate_hits"] = hits
    row["report_eligible"] = True
    row["alert_eligible"] = True
    row["alert_action"] = "ENTER_100"
    row["report_gate_source"] = "ENTER_100"
    row["report_gate"] = gate
    row["late_pre100_live_context_follow_up_reason"] = gate["gate_logic"]
    row["late_pre100_reference_ts"] = gate["late_pre100_reference_ts"]
    row["late_pre100_reference_mc"] = gate["late_pre100_reference_mc"]
    row["late_pre100_reference_holder_count"] = gate["late_pre100_reference_holder_count"]
    row["late_pre100_reference_liquidity_usd"] = gate["late_pre100_reference_liquidity_usd"]
    row.pop("forward_audit_action", None)
    row.pop("forward_audit_reason", None)
    return True
