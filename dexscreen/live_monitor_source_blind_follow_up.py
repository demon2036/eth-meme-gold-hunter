from __future__ import annotations

import os
from typing import Any


SOURCE_BLIND_DETECTOR = "SOURCE_BLIND_GOLD_WATCH"
SOURCE_BLIND_FOLLOW_UP_GATE = "SOURCE_BLIND_SNAPSHOT_FOLLOW_UP"
SEED_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_SEED_MIN_MARKET_CAP", "10000"))
SEED_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_SEED_MAX_MARKET_CAP", "100000"))
MIN_HOLDERS = int(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_HOLDERS", "101"))
MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_PRE_HOLDER_PROMOTION_MIN_LIQUIDITY", "5000"))
SUB100K_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_MARKET_CAP", "40000"))
SUB100K_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MAX_MARKET_CAP", "100000"))
SUB100K_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_LIQUIDITY", "15000"))
SUB100K_MIN_CHANGE_PCT = float(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_CHANGE", "100"))
SUB100K_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_SUB100K_BRIDGE_MIN_M5_BUYS", "8"))
QUIET_SUB100K_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MIN_MARKET_CAP", "40000"))
QUIET_SUB100K_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MAX_MARKET_CAP", "75000"))
QUIET_SUB100K_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MIN_LIQUIDITY", "18000"))
QUIET_SUB100K_MIN_H6_CHANGE_PCT = float(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MIN_H6_CHANGE_PCT", "300"))
QUIET_SUB100K_MAX_M5_BUYS = int(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MAX_M5_BUYS", "4"))
QUIET_SUB100K_MAX_HOLDERS = int(os.environ.get("DEXSCREEN_SOURCE_BLIND_QUIET_SUB100K_MAX_HOLDERS", "250"))
CONTINUATION_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_LATE_GOLD_WATCH_MIN_MARKET_CAP", "100000"))
CONTINUATION_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_CONTINUATION_MAX_MARKET_CAP", "250000"))
CONTINUATION_MIN_CHANGE_PCT = float(os.environ.get("DEXSCREEN_ENTER_100_CONTINUATION_MIN_CHANGE", "300"))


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


def _max_h1_h6_change_pct(row: dict[str, Any]) -> float:
    return max(_safe_float(row.get("h1_change_pct")), _safe_float(row.get("h6_change_pct")))


def _gate_hits(row: dict[str, Any]) -> list[str]:
    hits: list[str] = []
    for value in row.get("report_gate_hits") or []:
        gate = str(value or "").strip()
        if gate and gate not in hits:
            hits.append(gate)
    return hits


def source_blind_watch_reason(row: dict[str, Any]) -> str:
    if _gate_hits(row):
        return ""
    if str(row.get("primary_source") or "").strip() not in {"movers", "promo"}:
        return ""
    if _safe_float(row.get("liquidity_usd")) < MIN_LIQUIDITY:
        return ""
    market_cap = _safe_float(row.get("market_cap_usd"))
    if market_cap < SEED_MIN_MARKET_CAP or market_cap > SEED_MAX_MARKET_CAP:
        return ""
    return "source_blind_movers_or_promo_seed"


def row_is_source_blind_watch_candidate(row: dict[str, Any]) -> bool:
    return bool(source_blind_watch_reason(row))


def source_blind_follow_up_gate(row: dict[str, Any], seed: dict[str, Any] | None) -> dict[str, Any]:
    seed_action = str(seed.get("detector") or seed.get("action") or "") if seed else ""
    if not seed or seed_action != SOURCE_BLIND_DETECTOR:
        return {}
    if _address(row, "pair_address", "pair", "pool_address") != _address(seed, "pool_address"):
        return {}
    if _address(row, "token_address", "token") != _address(seed, "token_address"):
        return {}

    current_mc = _safe_float(row.get("market_cap_usd"))
    if current_mc <= 0 or current_mc > CONTINUATION_MAX_MARKET_CAP:
        return {}
    if _safe_int(row.get("holder_count")) < MIN_HOLDERS:
        return {}
    if _safe_float(row.get("liquidity_usd")) < MIN_LIQUIDITY:
        return {}

    max_h1_h6_change_pct = _max_h1_h6_change_pct(row)
    if (
        SUB100K_MIN_MARKET_CAP <= current_mc < SUB100K_MAX_MARKET_CAP
        and _safe_float(row.get("liquidity_usd")) >= SUB100K_MIN_LIQUIDITY
        and max_h1_h6_change_pct >= SUB100K_MIN_CHANGE_PCT
        and _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= SUB100K_MIN_M5_BUYS
    ):
        return {
            "gate_logic": "source_blind_snapshot_sub100k_holder_confirmed",
            "source_blind_trigger_ts": _safe_int(seed.get("trigger_ts")),
            "source_blind_market_cap_usd": _safe_float(seed.get("market_cap_usd")),
            "current_market_cap_usd": current_mc,
            "observed_holder_count": _safe_int(row.get("holder_count")),
            "observed_liquidity_usd": _safe_float(row.get("liquidity_usd")),
            "observed_h1_or_h6_change_pct": max_h1_h6_change_pct,
            "observed_m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        }

    if (
        QUIET_SUB100K_MIN_MARKET_CAP <= current_mc < QUIET_SUB100K_MAX_MARKET_CAP
        and _safe_float(row.get("liquidity_usd")) >= QUIET_SUB100K_MIN_LIQUIDITY
        and _safe_int(row.get("holder_count")) <= QUIET_SUB100K_MAX_HOLDERS
        and _safe_float(row.get("h6_change_pct")) >= QUIET_SUB100K_MIN_H6_CHANGE_PCT
        and _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) <= QUIET_SUB100K_MAX_M5_BUYS
    ):
        return {
            "gate_logic": "source_blind_snapshot_sub100k_quiet_h6_continuation",
            "source_blind_trigger_ts": _safe_int(seed.get("trigger_ts")),
            "source_blind_market_cap_usd": _safe_float(seed.get("market_cap_usd")),
            "current_market_cap_usd": current_mc,
            "observed_holder_count": _safe_int(row.get("holder_count")),
            "observed_liquidity_usd": _safe_float(row.get("liquidity_usd")),
            "observed_h1_or_h6_change_pct": max_h1_h6_change_pct,
            "observed_m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        }

    if (
        CONTINUATION_MIN_MARKET_CAP <= current_mc <= CONTINUATION_MAX_MARKET_CAP
        and max_h1_h6_change_pct >= CONTINUATION_MIN_CHANGE_PCT
    ):
        return {
            "gate_logic": "source_blind_snapshot_100k_continuation",
            "source_blind_trigger_ts": _safe_int(seed.get("trigger_ts")),
            "source_blind_market_cap_usd": _safe_float(seed.get("market_cap_usd")),
            "current_market_cap_usd": current_mc,
            "observed_holder_count": _safe_int(row.get("holder_count")),
            "observed_liquidity_usd": _safe_float(row.get("liquidity_usd")),
            "observed_h1_or_h6_change_pct": max_h1_h6_change_pct,
            "observed_m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        }

    return {}


def apply_source_blind_follow_up_promotion(row: dict[str, Any], seed: dict[str, Any] | None) -> bool:
    gate = source_blind_follow_up_gate(row, seed)
    if not gate:
        return False
    hits = _gate_hits(row)
    for gate_name in (SOURCE_BLIND_FOLLOW_UP_GATE, "ENTER_100"):
        if gate_name not in hits:
            hits.append(gate_name)
    row["report_gate_hits"] = hits
    row["report_eligible"] = True
    row["alert_eligible"] = True
    row["alert_action"] = "ENTER_100"
    row["report_gate_source"] = "ENTER_100"
    row["report_gate"] = gate
    row["source_blind_trigger_ts"] = gate["source_blind_trigger_ts"]
    row["source_blind_market_cap_usd"] = gate["source_blind_market_cap_usd"]
    row["source_blind_follow_up_reason"] = gate["gate_logic"]
    row.pop("forward_audit_action", None)
    row.pop("forward_audit_reason", None)
    return True
