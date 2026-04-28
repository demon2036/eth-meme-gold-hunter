from __future__ import annotations

import os
from typing import Any


PRE_HOLDER_DETECTOR = "PRE_HOLDER_GOLD_WATCH"
FOLLOW_UP_GATE = "PRE_HOLDER_FOLLOW_UP"
RETRACE_FOLLOW_UP_GATE = "PRE_HOLDER_RETRACE_FOLLOW_UP"
PROMOTION_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MAX_MARKET_CAP", "260000"))
PROMOTION_MAX_PRE_MARKET_CAP = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MAX_PRE_MARKET_CAP", "75000"))
PROMOTION_MIN_MULTIPLE_FROM_PRE = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_MULTIPLE", "2"))
PROMOTION_MIN_CHANGE_PCT = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_CHANGE_PCT", "100"))
PROMOTION_MIN_HOLDERS = int(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_HOLDERS", "101"))
PROMOTION_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_LIQUIDITY", "5000"))
PROMOTION_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_M5_BUYS", "4"))
PROMOTION_CONTINUATION_MIN_CHANGE = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_CONTINUATION_MIN_CHANGE", "300"))
PROMOTION_RETRACE_MAX_PRE_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MAX_PRE_MARKET_CAP", "40000")
)
PROMOTION_RETRACE_MAX_CURRENT_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MAX_CURRENT_MARKET_CAP", "35000")
)
PROMOTION_RETRACE_MIN_RATIO_FROM_PRE = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MIN_RATIO_FROM_PRE", "0.6")
)
PROMOTION_RETRACE_MAX_RATIO_FROM_PRE = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MAX_RATIO_FROM_PRE", "0.75")
)
PROMOTION_RETRACE_MIN_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MIN_LIQUIDITY", "8000")
)
PROMOTION_RETRACE_MIN_M5_BUYS = int(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MIN_M5_BUYS", "6")
)
PROMOTION_RETRACE_MIN_CHANGE_PCT = float(
    os.environ.get("DEXSCREEN_PRE_HOLDER_RETRACE_MIN_CHANGE_PCT", "900")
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


def _address(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = str(row.get(key) or "").strip().lower()
        if value:
            return value
    return ""


def _max_change_pct(row: dict[str, Any]) -> float:
    return max(
        _safe_float(row.get("m5_change_pct")),
        _safe_float(row.get("h1_change_pct")),
        _safe_float(row.get("h6_change_pct")),
    )


def _gate_hits(row: dict[str, Any]) -> list[str]:
    hits: list[str] = []
    for value in row.get("report_gate_hits") or []:
        gate = str(value or "").strip()
        if gate and gate not in hits:
            hits.append(gate)
    return hits


def pre_holder_follow_up_gate(row: dict[str, Any], pre_holder_alert: dict[str, Any] | None) -> dict[str, Any]:
    seed_action = str(pre_holder_alert.get("detector") or pre_holder_alert.get("action") or "") if pre_holder_alert else ""
    if not pre_holder_alert or seed_action != PRE_HOLDER_DETECTOR:
        return {}
    if _address(row, "pair_address", "pair", "pool_address") != _address(pre_holder_alert, "pool_address"):
        return {}
    if _address(row, "token_address", "token") != _address(pre_holder_alert, "token_address"):
        return {}

    current_mc = _safe_float(row.get("market_cap_usd"))
    pre_mc = _safe_float(pre_holder_alert.get("market_cap_usd"))
    if current_mc <= 0 or pre_mc <= 0 or pre_mc > PROMOTION_MAX_PRE_MARKET_CAP:
        return {}

    holder_count = _safe_int(row.get("holder_count"))
    if holder_count < PROMOTION_MIN_HOLDERS:
        return {}
    max_change_pct = _max_change_pct(row)
    observed_liquidity_usd = _safe_float(row.get("liquidity_usd"))
    observed_m5_buys = _safe_int(row.get("m5_buys") or row.get("tx_buys_m5"))
    multiple_from_pre = current_mc / pre_mc
    strong_continuation = max_change_pct >= PROMOTION_CONTINUATION_MIN_CHANGE

    standard_gate_ok = (
        current_mc <= PROMOTION_MAX_MARKET_CAP
        and multiple_from_pre >= PROMOTION_MIN_MULTIPLE_FROM_PRE
        and observed_liquidity_usd >= PROMOTION_MIN_LIQUIDITY
        and max_change_pct >= PROMOTION_MIN_CHANGE_PCT
        and (observed_m5_buys >= PROMOTION_MIN_M5_BUYS or strong_continuation)
    )
    if standard_gate_ok:
        return {
            "gate_name": FOLLOW_UP_GATE,
            "gate_logic": "pre_holder_follow_up_holder_confirmed_still_tradeable",
            "pre_holder_trigger_ts": _safe_int(pre_holder_alert.get("trigger_ts")),
            "pre_holder_market_cap_usd": pre_mc,
            "current_market_cap_usd_max": PROMOTION_MAX_MARKET_CAP,
            "current_market_cap_usd": current_mc,
            "multiple_from_pre_holder": round(multiple_from_pre, 6),
            "holder_count_min": PROMOTION_MIN_HOLDERS,
            "observed_holder_count": holder_count,
            "observed_liquidity_usd": observed_liquidity_usd,
            "observed_max_change_pct": max_change_pct,
            "observed_m5_buys": observed_m5_buys,
            "continuation_change_pct_min": PROMOTION_CONTINUATION_MIN_CHANGE,
            "strong_continuation_without_m5_buys": strong_continuation,
        }

    retrace_gate_ok = (
        pre_mc <= PROMOTION_RETRACE_MAX_PRE_MARKET_CAP
        and current_mc <= PROMOTION_RETRACE_MAX_CURRENT_MARKET_CAP
        and PROMOTION_RETRACE_MIN_RATIO_FROM_PRE <= multiple_from_pre <= PROMOTION_RETRACE_MAX_RATIO_FROM_PRE
        and observed_liquidity_usd >= PROMOTION_RETRACE_MIN_LIQUIDITY
        and observed_m5_buys >= PROMOTION_RETRACE_MIN_M5_BUYS
        and max_change_pct >= PROMOTION_RETRACE_MIN_CHANGE_PCT
    )
    if not retrace_gate_ok:
        return {}

    return {
        "gate_name": RETRACE_FOLLOW_UP_GATE,
        "gate_logic": "pre_holder_retrace_holder_confirmed_continuation",
        "pre_holder_trigger_ts": _safe_int(pre_holder_alert.get("trigger_ts")),
        "pre_holder_market_cap_usd": pre_mc,
        "current_market_cap_usd_max": PROMOTION_RETRACE_MAX_CURRENT_MARKET_CAP,
        "current_market_cap_usd": current_mc,
        "multiple_from_pre_holder": round(multiple_from_pre, 6),
        "holder_count_min": PROMOTION_MIN_HOLDERS,
        "observed_holder_count": holder_count,
        "observed_liquidity_usd": observed_liquidity_usd,
        "observed_max_change_pct": max_change_pct,
        "observed_m5_buys": observed_m5_buys,
        "retrace_ratio_from_pre_min": PROMOTION_RETRACE_MIN_RATIO_FROM_PRE,
        "retrace_ratio_from_pre_max": PROMOTION_RETRACE_MAX_RATIO_FROM_PRE,
        "retrace_change_pct_min": PROMOTION_RETRACE_MIN_CHANGE_PCT,
    }


def apply_pre_holder_follow_up_promotion(row: dict[str, Any], pre_holder_alert: dict[str, Any] | None) -> bool:
    gate = pre_holder_follow_up_gate(row, pre_holder_alert)
    if not gate:
        return False
    hits = _gate_hits(row)
    for gate_name in (FOLLOW_UP_GATE, str(gate.get("gate_name") or ""), "ENTER_100"):
        if gate_name not in hits:
            hits.append(gate_name)
    row["report_gate_hits"] = hits
    row["report_eligible"] = True
    row["alert_eligible"] = True
    row["alert_action"] = "ENTER_100"
    row["report_gate_source"] = "ENTER_100"
    row["report_gate"] = gate
    row["pre_holder_follow_up_reason"] = str(gate.get("gate_logic") or "pre_holder_confirmed_after_holder_cross")
    row["pre_holder_trigger_ts"] = gate["pre_holder_trigger_ts"]
    row["pre_holder_market_cap_usd"] = gate["pre_holder_market_cap_usd"]
    row.pop("forward_audit_action", None)
    row.pop("forward_audit_reason", None)
    return True
