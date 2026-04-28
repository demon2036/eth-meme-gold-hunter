from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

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
PACIFIC_TZ = ZoneInfo("America/Los_Angeles")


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


def _parse_row_trigger_time(row: dict[str, Any]) -> datetime | None:
    latest_event_time = str((row or {}).get("latest_event_time") or "").strip()
    if latest_event_time:
        try:
            parsed = datetime.fromisoformat(latest_event_time.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    for key, divisor in (("latest_event_ts_ms", 1000), ("latest_event_ts", 1), ("trigger_ts", 1)):
        try:
            raw = int((row or {}).get(key) or 0)
        except (TypeError, ValueError):
            raw = 0
        if raw > 0:
            return datetime.fromtimestamp(raw / divisor, timezone.utc)
    return None


def classify_narrative_candidate(row: dict[str, Any]) -> str:
    action = str(row.get("alert_action") or "").strip()
    gate_hits = set(_report_gate_hits(row))
    formal = _is_alert_eligible(row) and (action in FORMAL_ALERT_ACTIONS or bool(gate_hits.intersection(FORMAL_ALERT_ACTIONS)))
    if formal:
        has_follow_up_reason = any(str(row.get(key) or "").strip() for key in FOLLOW_UP_REASON_KEYS)
        direct_quant = bool(gate_hits.intersection(DIRECT_QUANT_GATES))
        if has_follow_up_reason or not direct_quant:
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


def _has_narrative(parsed: dict[str, Any]) -> bool:
    trigger = str(parsed.get("agent_narrative_trigger") or "").strip()
    return trigger not in NO_NARRATIVE_MARKERS


def _has_distribution(parsed: dict[str, Any], x_ca_prefetch: dict[str, Any] | None = None) -> bool:
    path = str(parsed.get("agent_distribution_path") or "").strip()
    if path not in NO_DISTRIBUTION_MARKERS and not path.startswith("无 "):
        return True
    return _prefetch_has_results(x_ca_prefetch)


def fast_prefetch_decision_for_candidate_class(
    candidate_class: str,
    *,
    parsed: dict[str, Any] | None,
    x_ca_prefetch: dict[str, Any] | None = None,
) -> dict[str, str] | None:
    parsed = parsed if isinstance(parsed, dict) else {}
    agent_decision = str(parsed.get("agent_decision") or "").strip().upper()
    if not agent_decision:
        return None
    has_narrative = _has_narrative(parsed)
    has_distribution = _has_distribution(parsed, x_ca_prefetch)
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
        if agent_decision == "ENTER_SMALL":
            return {
                "decision": ALLOW_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_allow",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_enter_small",
            }
        if not has_narrative and not has_distribution:
            return {
                "decision": VETO_FORMAL_DECISION,
                "adjudicator_result": "fast_prefetch_veto",
                "adjudicator_failure_reason": "",
                "decision_reason": trade_action or "fast_prefetch_missing_narrative_and_distribution",
            }
        return {
            "decision": ALLOW_FORMAL_DECISION,
            "adjudicator_result": "fast_prefetch_soft_allow",
            "adjudicator_failure_reason": "",
            "decision_reason": trade_action or "fast_prefetch_partial_evidence_kept_quant_formal",
        }
    return None


def row_is_pt_06_11_kol_boundary(row: dict[str, Any]) -> bool:
    try:
        kols = int((row or {}).get("kols") or 0)
    except (TypeError, ValueError):
        kols = 0
    if kols <= 0:
        return False
    if classify_narrative_candidate(row) != BOUNDARY_FORMAL_CLASS:
        return False
    trigger_time = _parse_row_trigger_time(row)
    if trigger_time is None:
        return False
    return 6 <= trigger_time.astimezone(PACIFIC_TZ).hour <= 11


def apply_pt_06_11_kols_veto(row: dict[str, Any], decision: dict[str, str] | None) -> dict[str, str] | None:
    if not isinstance(decision, dict):
        return decision
    if str(decision.get("decision") or "").strip() != ALLOW_FORMAL_DECISION:
        return decision
    if not row_is_pt_06_11_kol_boundary(row):
        return decision
    overridden = dict(decision)
    overridden["decision"] = VETO_FORMAL_DECISION
    overridden["adjudicator_result"] = "pt_06_11_kols_veto"
    overridden["adjudicator_failure_reason"] = str(overridden.get("adjudicator_failure_reason") or "")
    if not str(overridden.get("decision_reason") or "").strip():
        overridden["decision_reason"] = "pt_06_11_kols_zero_gold_cluster"
    return overridden
