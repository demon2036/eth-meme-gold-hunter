from __future__ import annotations

from typing import Any

HARD_PASS_CLASS = "hard_pass"
BOUNDARY_FORMAL_CLASS = "boundary_formal"
PROMOTABLE_NEAR_MISS_CLASS = "promotable_near_miss"
HARD_REJECT_CLASS = "hard_reject"

ALLOW_FORMAL_DECISION = "ALLOW_FORMAL"
VETO_FORMAL_DECISION = "VETO_FORMAL"
PROMOTE_TO_FORMAL_DECISION = "PROMOTE_TO_FORMAL"
REJECT_DECISION = "REJECT"
TIMEOUT_DECISION = "TIMEOUT"

FORMAL_ALERT_ACTIONS = {"ENTER_100", "ENTER_500"}
WATCH_ACTIONS = {"PRE_HOLDER_GOLD_WATCH", "UNKNOWN_HOLDER_GOLD_WATCH", "LATE_GOLD_WATCH"}
DIRECT_QUANT_GATES = {"dex_ignition", "dex_ignition_precision", "dex_ignition_precision_capture", "dex_mover_1m"}
FOLLOW_UP_REASON_KEYS = (
    "pre_holder_follow_up_reason",
    "source_blind_follow_up_reason",
    "late_pre100_live_context_follow_up_reason",
    "snapshot_gold_follow_up_reason",
)
MOVER_SOURCE_TAG = "movers"

NO_NARRATIVE_MARKERS = {
    "",
    "未能在预取文本中抽出真实叙事",
    "未找到真实叙事驱动",
}
NO_DISTRIBUTION_MARKERS = {
    "",
    "无",
    "无 精确 CA 传播",
}
BASELINE_ONLY_MARKERS = (
    "self_launch/baseline_only",
    "only launch plumbing",
    "launch plumbing",
    "official now live",
    "官方 now live",
    "now live on ethereum",
    "live on ethereum",
)


def _report_gate_hits(row: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for value in row.get("report_gate_hits") or []:
        gate = str(value or "").strip()
        if gate and gate not in seen:
            seen.append(gate)
    primary = str(row.get("report_gate_source") or "").strip()
    if primary and primary not in seen:
        seen.append(primary)
    return seen


def _is_alert_eligible(row: dict[str, Any]) -> bool:
    if "alert_eligible" in row:
        return bool(row.get("alert_eligible"))
    return bool(row.get("report_eligible"))


def _source_tags(row: dict[str, Any]) -> set[str]:
    return {str(value or "").strip() for value in row.get("source_tags") or [] if str(value or "").strip()}


def row_is_movers_hardpass_boundary(row: dict[str, Any]) -> bool:
    gate_hits = set(_report_gate_hits(row))
    if not (_is_alert_eligible(row) and bool(gate_hits.intersection(FORMAL_ALERT_ACTIONS))):
        return False
    if any(str(row.get(key) or "").strip() for key in FOLLOW_UP_REASON_KEYS):
        return False
    if not bool(gate_hits.intersection(DIRECT_QUANT_GATES)):
        return False
    return MOVER_SOURCE_TAG in _source_tags(row)


def classify_narrative_candidate(row: dict[str, Any]) -> str:
    action = str(row.get("alert_action") or "").strip()
    gate_hits = set(_report_gate_hits(row))
    formal = _is_alert_eligible(row) and (action in FORMAL_ALERT_ACTIONS or bool(gate_hits.intersection(FORMAL_ALERT_ACTIONS)))
    if formal:
        has_follow_up_reason = any(str(row.get(key) or "").strip() for key in FOLLOW_UP_REASON_KEYS)
        direct_quant = bool(gate_hits.intersection(DIRECT_QUANT_GATES))
        if has_follow_up_reason or not direct_quant or row_is_movers_hardpass_boundary(row):
            return BOUNDARY_FORMAL_CLASS
        return HARD_PASS_CLASS
    if _is_alert_eligible(row) and (action in WATCH_ACTIONS or bool(gate_hits.intersection(WATCH_ACTIONS))):
        return PROMOTABLE_NEAR_MISS_CLASS
    return HARD_REJECT_CLASS


def timeout_decision_for_candidate_class(candidate_class: str) -> dict[str, str]:
    candidate = str(candidate_class or "").strip()
    if candidate == BOUNDARY_FORMAL_CLASS:
        return {
            "decision": ALLOW_FORMAL_DECISION,
            "adjudicator_result": "timeout_allow",
            "adjudicator_failure_reason": "timeout",
            "decision_reason": "boundary_formal_timeout_defaults_to_allow",
        }
    if candidate == PROMOTABLE_NEAR_MISS_CLASS:
        return {
            "decision": REJECT_DECISION,
            "adjudicator_result": "timeout_no_promote",
            "adjudicator_failure_reason": "timeout",
            "decision_reason": "promotable_near_miss_timeout_defaults_to_no_promote",
        }
    return {
        "decision": REJECT_DECISION,
        "adjudicator_result": "not_needed",
        "adjudicator_failure_reason": "",
        "decision_reason": "candidate_class_does_not_require_adjudication",
    }


def _prefetch_has_results(x_ca_prefetch: dict[str, Any] | None) -> bool:
    if not isinstance(x_ca_prefetch, dict):
        return False
    results = x_ca_prefetch.get("results")
    return isinstance(results, list) and any(isinstance(item, dict) for item in results)


def _contains_baseline_only_marker(text: Any) -> bool:
    value = str(text or "").strip().lower()
    return bool(value) and any(marker in value for marker in BASELINE_ONLY_MARKERS)


def _safe_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _has_narrative(parsed: dict[str, Any]) -> bool:
    trigger = str(parsed.get("agent_narrative_trigger") or "").strip()
    return trigger not in NO_NARRATIVE_MARKERS and not _contains_baseline_only_marker(trigger)


def _prefetch_has_trusted_distribution(x_ca_prefetch: dict[str, Any] | None) -> bool:
    if not isinstance(x_ca_prefetch, dict):
        return False
    results = x_ca_prefetch.get("results")
    if not isinstance(results, list):
        return False
    for item in results:
        if not isinstance(item, dict):
            continue
        hint = str(item.get("classification_hint") or "").strip().lower()
        if hint.startswith("rejected"):
            continue
        if hint and not hint.startswith("ca_call"):
            continue
        combined = " ".join(
            str(item.get(key) or "")
            for key in ("actor", "screen_name", "display_name", "text", "title")
        ).lower()
        if not combined:
            return True
        if _contains_baseline_only_marker(combined):
            continue
        if "@official" in combined or " official " in f" {combined} ":
            continue
        return True
    return False


def _has_distribution(parsed: dict[str, Any], x_ca_prefetch: dict[str, Any] | None = None) -> bool:
    path = str(parsed.get("agent_distribution_path") or "").strip()
    if path not in NO_DISTRIBUTION_MARKERS and not path.startswith("无 ") and not _contains_baseline_only_marker(path):
        return True
    return _prefetch_has_trusted_distribution(x_ca_prefetch)


def _has_secondary_quant_support(row: dict[str, Any] | None) -> bool:
    payload = row if isinstance(row, dict) else {}
    if _safe_int(payload.get("smart_wallet_count")) >= 1:
        return True
    if _safe_int(payload.get("kol_hold_count")) >= 1:
        return True
    if _safe_int(payload.get("kols")) >= 2:
        return True
    return (
        _safe_float(payload.get("m5_change_pct")) >= 120.0
        and _safe_int(payload.get("m5_buys")) >= 8
        and _safe_float(payload.get("liquidity_usd")) >= 10_000.0
    )


def fast_prefetch_decision_for_candidate_class(
    candidate_class: str,
    *,
    parsed: dict[str, Any] | None,
    x_ca_prefetch: dict[str, Any] | None = None,
    row: dict[str, Any] | None = None,
) -> dict[str, str] | None:
    parsed = parsed if isinstance(parsed, dict) else {}
    agent_decision = str(parsed.get("agent_decision") or "").strip().upper()
    if not agent_decision:
        return None
    has_narrative = _has_narrative(parsed)
    has_distribution = _has_distribution(parsed, x_ca_prefetch)
    has_secondary_support = _has_secondary_quant_support(row)
    trade_action = str(parsed.get("agent_trade_action") or "").strip()

    if str(candidate_class or "").strip() == PROMOTABLE_NEAR_MISS_CLASS:
        if agent_decision == "ENTER_SMALL" and has_narrative and has_distribution:
            return {
                "decision": PROMOTE_TO_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_promote",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_enter_small_with_narrative_and_distribution",
            }
        return {
            "decision": REJECT_DECISION,
            "adjudicator_result": "fast_prefetch_no_promote",
            "adjudicator_failure_reason": "",
            "decision_reason": trade_action or "fast_prefetch_did_not_meet_promotion_threshold",
        }

    if str(candidate_class or "").strip() == BOUNDARY_FORMAL_CLASS:
        if agent_decision == "AVOID":
            return {
                "decision": VETO_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_veto",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_avoid",
            }
        if agent_decision == "ENTER_SMALL" and has_narrative and has_distribution:
            return {
                "decision": ALLOW_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_allow",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_enter_small_with_full_evidence",
            }
        if not has_narrative and not has_distribution:
            return {
                "decision": VETO_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_veto",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_missing_narrative_and_distribution",
            }
        if not has_secondary_support:
            return {
                "decision": VETO_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_veto",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_partial_evidence_without_secondary_support",
            }
        return {
            "decision": ALLOW_FORMAL_DECISION,
            "adjudicator_result": "fast_prefetch_soft_allow",
            "adjudicator_failure_reason": "",
            "decision_reason": trade_action or "fast_prefetch_partial_evidence_with_secondary_support",
        }
    return None
