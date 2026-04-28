from __future__ import annotations

import dexscreen.live_monitor as lm
from dexscreen.live_monitor import AdjudicationState, DEFAULT_CONFIG_PATH, LiveMonitor, enrich_board_with_alert_outcomes
from dexscreen.store import DexscreenStore
from dexscreen.live_monitor_narrative_adjudication import (
    ALLOW_FORMAL_DECISION,
    BOUNDARY_FORMAL_CLASS,
    HARD_PASS_CLASS,
    HARD_REJECT_CLASS,
    PROMOTE_TO_FORMAL_DECISION,
    PROMOTABLE_NEAR_MISS_CLASS,
    REJECT_DECISION,
    VETO_FORMAL_DECISION,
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


def test_run_adjudication_promotes_near_miss_when_fast_prefetch_returns_enter_small(monkeypatch) -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xpromotefast",
        "symbol": "PFAST",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 42_000.0,
        "liquidity_usd": 13_000.0,
        "m5_change_pct": 170.0,
        "m5_buys": 10,
        "holder_count": 90,
    }
    with monitor.lock:
        monitor._enqueue_adjudication_locked(row)

    monkeypatch.setattr(lm, "build_report_summary", lambda _row: {"alert_time_utc": "2026-04-28T00:00:00+00:00"})
    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda *_args, **_kwargs: {"status": "ok", "results": [{"id": 1}]})
    monkeypatch.setattr(
        lm,
        "build_prefetch_fallback_report",
        lambda *_args, **_kwargs: "ALERT: ENTER_SMALL | 情绪触发点 = AI meme driver | 传播路径 = KOL 精确 CA 传播 | 交易动作 = T0 小仓优先",
    )

    monitor._run_adjudication("0xpromotefast")

    state = monitor.adjudication_states["0xpromotefast"]
    assert state.status == "done"
    assert state.decision == PROMOTE_TO_FORMAL_DECISION
    assert state.adjudicator_result == "fast_prefetch_promote"


def test_run_adjudication_vetoes_boundary_formal_when_fast_prefetch_finds_no_narrative(monkeypatch) -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xvetoedge",
        "symbol": "VETO",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h1", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 47_000.0,
        "liquidity_usd": 11_000.0,
        "m5_change_pct": 88.0,
        "m5_buys": 4,
        "holder_count": 132,
    }
    with monitor.lock:
        monitor._enqueue_adjudication_locked(row)

    monkeypatch.setattr(lm, "build_report_summary", lambda _row: {"alert_time_utc": "2026-04-28T00:00:00+00:00"})
    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda *_args, **_kwargs: {"status": "empty", "results": []})
    monkeypatch.setattr(
        lm,
        "build_prefetch_fallback_report",
        lambda *_args, **_kwargs: "ALERT: WATCH | 情绪触发点 = 未能在预取文本中抽出真实叙事 | 传播路径 = 无 精确 CA 传播 | 交易动作 = T0 不进场",
    )

    monitor._run_adjudication("0xvetoedge")

    state = monitor.adjudication_states["0xvetoedge"]
    assert state.status == "done"
    assert state.decision == VETO_FORMAL_DECISION
    assert state.adjudicator_result == "fast_prefetch_veto"


def test_run_adjudication_vetoes_morning_pt_kol_boundary_even_when_fast_prefetch_allows(monkeypatch) -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xmorningkol",
        "symbol": "MORNKOL",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h6", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["board_rank"],
        "latest_event_time": "2026-04-28T15:00:00+00:00",
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 38_000.0,
        "liquidity_usd": 11_000.0,
        "m5_change_pct": 26.0,
        "m5_buys": 6,
        "holder_count": 132,
        "kols": 2,
    }
    with monitor.lock:
        monitor._enqueue_adjudication_locked(row)

    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda *_args, **_kwargs: {"status": "ok", "results": [{"id": 1}]})
    monkeypatch.setattr(
        lm,
        "build_prefetch_fallback_report",
        lambda *_args, **_kwargs: "ALERT: ENTER_SMALL | 情绪触发点 = 社媒延续 | 传播路径 = KOL 精确 CA 传播 | 交易动作 = T0 小仓优先",
    )

    monitor._run_adjudication("0xmorningkol")

    state = monitor.adjudication_states["0xmorningkol"]
    assert state.status == "done"
    assert state.decision == VETO_FORMAL_DECISION
    assert state.adjudicator_result == "pt_06_11_kols_veto"


def test_run_adjudication_keeps_kol_boundary_outside_morning_pt_window(monkeypatch) -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xafternoonkol",
        "symbol": "AFTKOL",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h6", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["board_rank"],
        "latest_event_time": "2026-04-28T21:00:00+00:00",
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 38_000.0,
        "liquidity_usd": 11_000.0,
        "m5_change_pct": 26.0,
        "m5_buys": 6,
        "holder_count": 132,
        "kols": 2,
    }
    with monitor.lock:
        monitor._enqueue_adjudication_locked(row)

    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda *_args, **_kwargs: {"status": "ok", "results": [{"id": 1}]})
    monkeypatch.setattr(
        lm,
        "build_prefetch_fallback_report",
        lambda *_args, **_kwargs: "ALERT: ENTER_SMALL | 情绪触发点 = 社媒延续 | 传播路径 = KOL 精确 CA 传播 | 交易动作 = T0 小仓优先",
    )

    monitor._run_adjudication("0xafternoonkol")

    state = monitor.adjudication_states["0xafternoonkol"]
    assert state.status == "done"
    assert state.decision == ALLOW_FORMAL_DECISION
    assert state.adjudicator_result == "fast_prefetch_allow"


def test_run_adjudication_keeps_morning_pt_boundary_without_kols(monkeypatch) -> None:
    monitor = _monitor()
    row = {
        "token_address": "0xmorningnokols",
        "symbol": "MORNNOK",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h6", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["board_rank"],
        "latest_event_time": "2026-04-28T15:00:00+00:00",
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 38_000.0,
        "liquidity_usd": 11_000.0,
        "m5_change_pct": 26.0,
        "m5_buys": 6,
        "holder_count": 132,
        "kols": 0,
    }
    with monitor.lock:
        monitor._enqueue_adjudication_locked(row)

    monkeypatch.setattr(lm, "prefetch_x_ca_evidence", lambda *_args, **_kwargs: {"status": "ok", "results": [{"id": 1}]})
    monkeypatch.setattr(
        lm,
        "build_prefetch_fallback_report",
        lambda *_args, **_kwargs: "ALERT: ENTER_SMALL | 情绪触发点 = 社媒延续 | 传播路径 = KOL 精确 CA 传播 | 交易动作 = T0 小仓优先",
    )

    monitor._run_adjudication("0xmorningnokols")

    state = monitor.adjudication_states["0xmorningnokols"]
    assert state.status == "done"
    assert state.decision == ALLOW_FORMAL_DECISION
    assert state.adjudicator_result == "fast_prefetch_allow"


def test_hard_pass_quant_formal_records_without_adjudication_state(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    row = {
        "token_address": "0xhardpassformal",
        "pair_address": "0xpair-hardpassformal",
        "symbol": "HPASS",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "dex_ignition_precision",
        "report_gate_hits": ["dex_ignition_precision", "ENTER_100"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 12_000.0,
        "liquidity_usd": 9_000.0,
        "m5_change_pct": 180.0,
        "m5_buys": 9,
        "holder_count": 160,
    }

    enrich_board_with_alert_outcomes([row], store=store, current_ts=1300)

    alert = store.get_latest_alert_for_token(token_address="0xhardpassformal", detector="dex_ignition_precision")
    assert alert is not None


def test_boundary_formal_requires_allow_and_can_be_vetoed(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    row = {
        "token_address": "0xboundaryformal",
        "pair_address": "0xpair-boundaryformal",
        "symbol": "BFORM",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h1", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 48_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 90.0,
        "m5_buys": 4,
        "holder_count": 140,
    }

    enrich_board_with_alert_outcomes([row], store=store, current_ts=1300)
    assert store.get_latest_alert_for_token(token_address="0xboundaryformal", detector="ENTER_100") is None

    veto_state = AdjudicationState(
        token_address="0xboundaryformal",
        candidate_class=BOUNDARY_FORMAL_CLASS,
        status="done",
        decision=VETO_FORMAL_DECISION,
        adjudicator_result="narrative_veto",
    )
    enrich_board_with_alert_outcomes([row], store=store, current_ts=1301, adjudication_states={"0xboundaryformal": veto_state})
    assert store.get_latest_alert_for_token(token_address="0xboundaryformal", detector="ENTER_100") is None

    allow_state = AdjudicationState(
        token_address="0xboundaryformal",
        candidate_class=BOUNDARY_FORMAL_CLASS,
        status="done",
        decision=ALLOW_FORMAL_DECISION,
        adjudicator_result="narrative_allow",
    )
    enrich_board_with_alert_outcomes([row], store=store, current_ts=1302, adjudication_states={"0xboundaryformal": allow_state})
    assert store.get_latest_alert_for_token(token_address="0xboundaryformal", detector="ENTER_100") is not None


def test_promotable_near_miss_only_formalizes_after_promote(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    row = {
        "token_address": "0xpromotenearmiss",
        "pair_address": "0xpair-promotenearmiss",
        "symbol": "PROM",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 45_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 160.0,
        "m5_buys": 8,
        "holder_count": 90,
    }

    enrich_board_with_alert_outcomes([row], store=store, current_ts=1300)
    assert store.get_latest_alert_for_token(token_address="0xpromotenearmiss", detector="ENTER_100") is None

    promote_state = AdjudicationState(
        token_address="0xpromotenearmiss",
        candidate_class=PROMOTABLE_NEAR_MISS_CLASS,
        status="done",
        decision=PROMOTE_TO_FORMAL_DECISION,
        adjudicator_result="narrative_promote",
    )
    enrich_board_with_alert_outcomes([row], store=store, current_ts=1301, adjudication_states={"0xpromotenearmiss": promote_state})
    assert store.get_latest_alert_for_token(token_address="0xpromotenearmiss", detector="ENTER_100") is not None
