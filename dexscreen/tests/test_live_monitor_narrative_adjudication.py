from __future__ import annotations

from dexscreen.live_monitor import DEFAULT_CONFIG_PATH, LiveMonitor
from dexscreen.live_monitor_narrative_adjudication import (
    ALLOW_FORMAL_DECISION,
    BOUNDARY_FORMAL_CLASS,
    HARD_PASS_CLASS,
    HARD_REJECT_CLASS,
    PROMOTABLE_NEAR_MISS_CLASS,
    REJECT_DECISION,
    classify_narrative_candidate,
    timeout_decision_for_candidate_class,
)


def _monitor() -> LiveMonitor:
    return LiveMonitor(
        config_path=DEFAULT_CONFIG_PATH,
        host="127.0.0.1",
        port=18082,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )


def test_classify_narrative_candidate_marks_strong_quant_formal_as_hard_pass() -> None:
    row = {
        "token_address": "0xhardpass",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "dex_ignition_precision",
        "report_gate_hits": ["dex_ignition_precision", "ENTER_100"],
        "m5_change_pct": 180.0,
        "m5_buys": 10,
        "liquidity_usd": 20_000.0,
        "market_cap_usd": 12_000.0,
    }

    assert classify_narrative_candidate(row) == HARD_PASS_CLASS


def test_classify_narrative_candidate_marks_follow_up_formal_as_boundary_formal() -> None:
    row = {
        "token_address": "0xboundary",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h1", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "market_cap_usd": 55_000.0,
        "m5_buys": 4,
    }

    assert classify_narrative_candidate(row) == BOUNDARY_FORMAL_CLASS


def test_classify_narrative_candidate_marks_watch_lane_as_promotable_near_miss() -> None:
    row = {
        "token_address": "0xpromote",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "market_cap_usd": 44_000.0,
    }

    assert classify_narrative_candidate(row) == PROMOTABLE_NEAR_MISS_CLASS


def test_classify_narrative_candidate_marks_weak_row_as_hard_reject() -> None:
    row = {
        "token_address": "0xreject",
        "report_eligible": False,
        "alert_eligible": False,
        "report_gate_source": "",
        "report_gate_hits": [],
        "market_cap_usd": 2_000.0,
    }

    assert classify_narrative_candidate(row) == HARD_REJECT_CLASS


def test_timeout_decision_defaults_allow_boundary_and_reject_promotable() -> None:
    boundary = timeout_decision_for_candidate_class(BOUNDARY_FORMAL_CLASS)
    promotable = timeout_decision_for_candidate_class(PROMOTABLE_NEAR_MISS_CLASS)

    assert boundary["decision"] == ALLOW_FORMAL_DECISION
    assert boundary["adjudicator_failure_reason"] == "timeout"
    assert promotable["decision"] == REJECT_DECISION
    assert promotable["adjudicator_failure_reason"] == "timeout"


def test_monitor_enqueue_adjudication_tracks_queued_state() -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xqueueprov",
        "symbol": "QUEUE",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 42_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 140.0,
        "m5_buys": 8,
    }

    with monitor.lock:
        queued = monitor._enqueue_adjudication_locked(row)
        state = monitor.adjudication_states["0xqueueprov"]

    assert queued is True
    assert state.status == "queued"
    assert state.candidate_class == PROMOTABLE_NEAR_MISS_CLASS
