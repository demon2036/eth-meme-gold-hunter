from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path


def load_audit_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_live_goal_completion_audit.py"
    spec = importlib.util.spec_from_file_location("update_live_goal_completion_audit", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_strict_accuracy_item_reports_measured_gold_rate_without_stale_no_alert_gap() -> None:
    audit = load_audit_module()

    item = audit.build_strict_accuracy_completion_item(
        {
            "accuracy_status": "measured",
            "total_alerts": 19,
            "completed_alerts": 10,
            "hit_alerts": 5,
            "gold_dog_hit_alerts": 1,
            "gold_dog_hit_rate_pct": 10.0,
        }
    )

    assert item["status"] == "in_progress"
    assert item["evidence"]["completed_alerts"] == 10
    assert item["evidence"]["gold_dog_hit_rate_pct"] == 10.0
    assert "No strict ENTER_100 alerts" not in item["gap"]


def test_continuous_runtime_item_marks_12h_plus_observer_span_complete() -> None:
    audit = load_audit_module()

    item = audit.build_continuous_runtime_completion_item(
        first_observed_at_utc="2026-04-26T05:47:58+00:00",
        latest_observed_at_utc="2026-04-27T12:07:27+00:00",
        enhanced_observer_records=580,
    )

    assert item["status"] == "complete"
    assert item["evidence"]["runtime_hours"] >= 12.0
    assert item["gap"] == ""


def test_continuous_runtime_item_stays_incomplete_before_12h() -> None:
    audit = load_audit_module()

    item = audit.build_continuous_runtime_completion_item(
        first_observed_at_utc="2026-04-27T00:00:00+00:00",
        latest_observed_at_utc="2026-04-27T06:00:00+00:00",
        enhanced_observer_records=100,
    )

    assert item["status"] == "incomplete"
    assert item["evidence"]["runtime_hours"] == 6.0
    assert "has not yet accumulated 12h" in item["gap"]


def test_load_live_api_falls_back_to_persisted_live_state_after_api_timeouts(tmp_path, monkeypatch) -> None:
    audit = load_audit_module()
    live_state = tmp_path / "live_state.json"
    live_state.write_text(json.dumps({"ok": True, "runtime_status": "ok", "board": []}), encoding="utf-8")
    monkeypatch.setattr(audit, "LIVE_STATE_PATH", live_state, raising=False)
    monkeypatch.setattr(audit.time, "sleep", lambda _seconds: None)

    def raise_timeout(*_args, **_kwargs):
        raise TimeoutError("api timed out")

    monkeypatch.setattr(audit.urllib.request, "urlopen", raise_timeout)

    assert audit.load_live_api() == {"ok": True, "runtime_status": "ok", "board": []}


def test_runtime_output_root_env_overrides_runtime_inputs_but_not_default_audit_output(tmp_path, monkeypatch) -> None:
    runtime_root = tmp_path / "runtime"
    monkeypatch.setenv("DEXSCREEN_RUNTIME_OUTPUT_ROOT", str(runtime_root))

    audit = load_audit_module()

    expected_root = runtime_root.resolve()
    assert audit.ROOT == expected_root
    assert audit.DB_PATH == expected_root / "dexscreen.db"
    assert audit.LIVE_STATE_PATH == expected_root / "live_state.json"
    assert audit.OBSERVER_PATH == expected_root / "live_coverage_observer_12h.jsonl"
    assert audit.OUTPUT == Path(audit.__file__).resolve().parent / "live_goal_completion_audit.json"


def test_live_api_url_env_override_updates_audit_api_target(monkeypatch) -> None:
    monkeypatch.setenv("DEXSCREEN_LIVE_API_URL", "http://127.0.0.1:28083/api/live")

    audit = load_audit_module()

    assert audit.API_URL == "http://127.0.0.1:28083/api/live"


def test_late_gold_watch_item_marks_still_open_actionable_late_count_as_active_blocker() -> None:
    audit = load_audit_module()

    item = audit.build_late_gold_watch_completion_item(
        [{"symbol": "FIGHT", "token_address": "0xfight"}],
        latest_observer_count=10,
        late_gold_watch_classification=[
            {"symbol": "FIGHT", "token_address": "0xfight", "classification": "missed_pre100_window"}
        ],
        counterfactual_summary={
            "still_open": [
                {"token_address": "0xfight", "symbol": "FIGHT", "actionable": True},
            ]
        },
    )

    assert item["status"] == "active_tripwire"
    assert item["evidence"]["api_late_gold_watch_count"] == 1
    assert item["evidence"]["latest_observer_late_gold_watch_count"] == 10
    assert item["evidence"]["late_gold_watch_classification_counts"]["missed_pre100_window"] == 1
    assert item["evidence"]["still_open_actionable_late_count"] == 1
    assert "FIGHT" in item["gap"]


def test_late_gold_watch_item_downgrades_source_late_only_queue_to_monitoring() -> None:
    audit = load_audit_module()

    item = audit.build_late_gold_watch_completion_item(
        [{"symbol": "SOURCE", "token_address": "0xsource"}],
        latest_observer_count=7,
        late_gold_watch_classification=[
            {"symbol": "SOURCE", "token_address": "0xsource", "classification": "source_late_first_seen_after_100k"}
        ],
        counterfactual_summary={"still_open": []},
    )

    assert item["status"] == "monitoring_source_late"
    assert item["evidence"]["api_late_gold_watch_count"] == 1
    assert item["evidence"]["late_gold_watch_classification_counts"]["source_late_first_seen_after_100k"] == 1
    assert item["evidence"]["still_open_actionable_late_count"] == 0
    assert "source/context-late" in item["gap"]


def test_load_strict_outcomes_by_gate_groups_alerts_by_follow_up_logic_and_gate_source(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE alerts(detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, gain_pct REAL, holder_count INTEGER, gold_dog_success INTEGER, gold_dog_status TEXT, "
        "status_6h TEXT, success_6h INTEGER, peak_market_cap_usd_6h REAL, gain_pct_6h REAL, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    conn.executemany(
        "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
        [
            (
                "ENTER_100",
                "0xpool-pre",
                "0xpre",
                1000,
                50_000.0,
                json.dumps(
                    {
                        "symbol": "PRE",
                        "report_gate_source": "ENTER_100",
                        "report_gate": {"gate_logic": "pre_holder_follow_up_holder_confirmed_still_tradeable"},
                    }
                ),
            ),
            (
                "ENTER_100",
                "0xpool-sb",
                "0xsb",
                1100,
                48_388.0,
                json.dumps(
                    {
                        "symbol": "SB",
                        "report_gate_source": "ENTER_100",
                        "source_blind_follow_up_reason": "source_blind_snapshot_sub100k_quiet_h6_continuation",
                    }
                ),
            ),
            (
                "ENTER_100",
                "0xpool-base",
                "0xbase",
                1200,
                10_500.0,
                json.dumps(
                    {
                        "symbol": "BASE",
                        "report_gate_source": "dex_ignition_precision",
                    }
                ),
            ),
        ],
    )
    conn.executemany(
        "INSERT INTO alert_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-pre", 1000, "TP", 1, 130_000.0, 160.0, 150, 1, "gold", "TP", 1, 130_000.0, 160.0, 1, "gold"),
            ("ENTER_100", "0xpool-sb", 1100, "TP", 1, 110_000.0, 127.0, 192, 1, "gold", "TP", 1, 110_000.0, 127.0, 1, "gold"),
            ("ENTER_100", "0xpool-base", 1200, "FP", 0, 11_000.0, 4.5, 90, 0, "miss", "FP", 0, 11_000.0, 4.5, 0, "miss"),
        ],
    )
    conn.commit()
    conn.close()

    grouped = audit.load_strict_outcomes_by_gate(db_path=db_path)

    assert grouped["pre_holder_follow_up_holder_confirmed_still_tradeable"]["total_alerts"] == 1
    assert grouped["pre_holder_follow_up_holder_confirmed_still_tradeable"]["gold_dog_hit_alerts"] == 1
    assert grouped["source_blind_snapshot_sub100k_quiet_h6_continuation"]["total_alerts"] == 1
    assert grouped["source_blind_snapshot_sub100k_quiet_h6_continuation"]["hit_alerts"] == 1
    assert grouped["dex_ignition_precision"]["total_alerts"] == 1
    assert grouped["dex_ignition_precision"]["hit_alerts"] == 0


def test_load_strict_outcomes_by_gate_surfaces_experiment_attribution(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE alerts(detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, gain_pct REAL, holder_count INTEGER, gold_dog_success INTEGER, gold_dog_status TEXT, "
        "status_6h TEXT, success_6h INTEGER, peak_market_cap_usd_6h REAL, gain_pct_6h REAL, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    conn.execute(
        "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
        (
            "ENTER_100",
            "0xpool-exp",
            "0xexp",
            1300,
            25_000.0,
            json.dumps(
                {
                    "symbol": "EXP",
                    "report_gate_source": "ENTER_100",
                    "strategy_experiment_id": "exp/narr-boundary-v1",
                    "strategy_branch": "exp/narr-boundary-v1",
                    "adjudicator_mode": "boundary_only",
                    "decision_path": "quant_formal->narrative_allow",
                }
            ),
        ),
    )
    conn.execute(
        "INSERT INTO alert_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("ENTER_100", "0xpool-exp", 1300, "TP", 1, 120_000.0, 120.0, 160, 1, "gold", "TP", 1, 120_000.0, 120.0, 1, "gold"),
    )
    conn.commit()
    conn.close()

    grouped = audit.load_strict_outcomes_by_gate(db_path=db_path)

    gate = grouped["ENTER_100"]
    assert gate["by_experiment"]["exp/narr-boundary-v1"]["total_alerts"] == 1
    assert gate["by_experiment"]["exp/narr-boundary-v1"]["gold_dog_hit_alerts"] == 1


def test_load_strict_outcomes_by_trigger_time_bucket_groups_formals_by_pt_bucket(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE alerts(detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, gain_pct REAL, holder_count INTEGER, gold_dog_success INTEGER, gold_dog_status TEXT, "
        "status_6h TEXT, success_6h INTEGER, peak_market_cap_usd_6h REAL, gain_pct_6h REAL, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    conn.executemany(
        "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-00", "0x00", 1767259800, 18_000.0, json.dumps({"symbol": "NIGHT"})),
            ("ENTER_100", "0xpool-06", "0x06", 1767281400, 24_000.0, json.dumps({"symbol": "MORNING"})),
            ("ENTER_100", "0xpool-06-pending", "0x06p", 1767281460, 26_000.0, json.dumps({"symbol": "MORNINGP"})),
            ("ENTER_100", "0xpool-12", "0x12", 1767303000, 42_000.0, json.dumps({"symbol": "AFTERNOON"})),
            ("ENTER_100", "0xpool-18", "0x18", 1767324600, 65_000.0, json.dumps({"symbol": "EVENING"})),
        ],
    )
    conn.executemany(
        "INSERT INTO alert_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-00", 1767259800, "hit_100", 1, 48_000.0, 166.0, 140, 1, "gold", "hit_100", 1, 48_000.0, 166.0, 1, "gold"),
            ("ENTER_100", "0xpool-06", 1767281400, "miss_100", 0, 26_000.0, 8.0, 120, 0, "miss", "miss_100", 0, 26_000.0, 8.0, 0, "miss"),
            ("ENTER_100", "0xpool-06-pending", 1767281460, "pending_1h", 0, 27_000.0, 3.0, 110, 0, "pending_1h", "pending_6h", 0, 27_000.0, 3.0, 0, "pending_6h"),
            ("ENTER_100", "0xpool-12", 1767303000, "hit_100", 1, 61_000.0, 45.0, 160, 0, "miss", "hit_100", 1, 61_000.0, 45.0, 0, "miss"),
            ("ENTER_100", "0xpool-18", 1767324600, "miss_100", 0, 69_000.0, 6.0, 200, 0, "miss", "miss_100", 0, 69_000.0, 6.0, 0, "miss"),
        ],
    )
    conn.commit()
    conn.close()
    grouped = audit.load_strict_outcomes_by_trigger_time_bucket(db_path=db_path)

    assert grouped["00-05"]["total_alerts"] == 1
    assert grouped["00-05"]["completed_alerts"] == 1
    assert grouped["00-05"]["gold_dog_hit_alerts"] == 1

    assert grouped["06-11"]["total_alerts"] == 2
    assert grouped["06-11"]["completed_alerts"] == 1
    assert grouped["06-11"]["gold_dog_hit_alerts"] == 0

    assert grouped["12-17"]["total_alerts"] == 1
    assert grouped["12-17"]["completed_alerts"] == 1
    assert grouped["12-17"]["hit_alerts"] == 1

    assert grouped["18-23"]["total_alerts"] == 1
    assert grouped["18-23"]["completed_alerts"] == 1
    assert grouped["18-23"]["hit_alerts"] == 0


def test_load_strict_outcomes_by_experiment_groups_by_gate(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE alerts(detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, gain_pct REAL, holder_count INTEGER, gold_dog_success INTEGER, gold_dog_status TEXT, "
        "status_6h TEXT, success_6h INTEGER, peak_market_cap_usd_6h REAL, gain_pct_6h REAL, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    conn.executemany(
        "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
        [
            (
                "ENTER_100",
                "0xpool-exp1",
                "0xexp1",
                1000,
                25_000.0,
                json.dumps({"report_gate_source": "dex_ignition_precision", "strategy_experiment_id": "exp/a"}),
            ),
            (
                "ENTER_100",
                "0xpool-exp2",
                "0xexp2",
                1100,
                55_000.0,
                json.dumps({"report_gate_source": "ENTER_100", "strategy_experiment_id": "exp/a", "pre_holder_follow_up_reason": "x"}),
            ),
        ],
    )
    conn.executemany(
        "INSERT INTO alert_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-exp1", 1000, "TP", 1, 130_000.0, 140.0, 150, 1, "gold", "TP", 1, 130_000.0, 140.0, 1, "gold"),
            ("ENTER_100", "0xpool-exp2", 1100, "FP", 0, 70_000.0, 10.0, 90, 0, "miss", "FP", 0, 70_000.0, 10.0, 0, "miss"),
        ],
    )
    conn.commit()
    conn.close()

    grouped = audit.load_strict_outcomes_by_experiment(db_path=db_path)

    assert grouped["exp/a"]["total_alerts"] == 2
    assert grouped["exp/a"]["by_gate"]["dex_ignition_precision"]["gold_dog_hit_alerts"] == 1
    assert grouped["exp/a"]["by_gate"]["pre_holder_follow_up_holder_confirmed_still_tradeable"]["hit_alerts"] == 0


def test_load_gold_hunter_refresher_status_reports_pid_and_latest_candidate_timestamp(tmp_path, monkeypatch) -> None:
    audit = load_audit_module()
    pid_path = tmp_path / "gold_hunter_refresher_12h.pid"
    candidates_path = tmp_path / "candidates_seen.jsonl"
    pid_path.write_text("7654\n", encoding="utf-8")
    candidates_path.write_text(
        "\n".join(
            [
                json.dumps({"seen_utc": "2026-04-27T12:00:00+00:00", "symbol": "OLD"}),
                json.dumps({"seen_utc": "2026-04-27T13:07:00+00:00", "symbol": "NEW"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "pid_alive", lambda pid: int(pid) == 7654)

    status = audit.load_gold_hunter_refresher_status(
        pid_path=pid_path,
        candidates_path=candidates_path,
        log_path=tmp_path / "gold_hunter_refresher_12h.log",
    )

    assert status["pid"] == "7654"
    assert status["alive"] is True
    assert status["latest_candidate_seen_utc"] == "2026-04-27T13:07:00+00:00"
    assert status["latest_candidate_symbol"] == "NEW"


def test_classify_late_gold_watch_rows_identifies_actionable_and_source_late_cases(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE snapshots("
        "token_address TEXT, ts INTEGER, market_cap_usd REAL, "
        "price_change_m5_pct REAL, price_change_h1_pct REAL, price_change_h6_pct REAL, "
        "tx_buys_m5 INTEGER, holder_count INTEGER, raw_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE candidates_seen("
        "candidate_id TEXT PRIMARY KEY, chain TEXT NOT NULL, token_address TEXT, pair_address TEXT, "
        "symbol TEXT, token_name TEXT, seen_ts INTEGER NOT NULL, market_cap_usd REAL, market_cap_source TEXT, "
        "decision TEXT NOT NULL, no_alert_reason TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}')"
    )
    conn.executemany(
        "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("0xsource", 1000, 200_000.0, 3.0, 4.0, 5.0, 1, 180, json.dumps({"source": "live_board"})),
            ("0xsource", 1060, 90_000.0, 3.0, 4.0, 5.0, 1, 180, json.dumps({"source": "live_board"})),
            ("0xalready", 1000, 10_000.0, 150.0, 0.0, 0.0, 8, 180, json.dumps({"source": "live_board"})),
            ("0xalready", 1060, 90_000.0, 5.0, 0.0, 0.0, 8, 180, json.dumps({"source": "live_board"})),
            ("0xwindow", 1000, 10_000.0, 5.0, 0.0, 0.0, 1, 80, json.dumps({"source": "live_board"})),
            ("0xwindow", 1060, 90_000.0, 80.0, 0.0, 0.0, 18, 180, json.dumps({"source": "live_board"})),
            ("0xwindow", 1120, 120_000.0, 130.0, 0.0, 0.0, 20, 180, json.dumps({"source": "live_board"})),
            ("0xnogate", 1000, 20_000.0, 5.0, 0.0, 0.0, 2, 220, json.dumps({"source": "movers_poll"})),
            ("0xnogate", 1060, 95_000.0, 80.0, 0.0, 0.0, 6, 220, json.dumps({"source": "movers_poll"})),
            ("0xnogate", 1120, 120_000.0, 130.0, 0.0, 0.0, 8, 220, json.dumps({"source": "movers_poll"})),
            ("0xcandidate", 1000, 20_000.0, 5.0, 0.0, 0.0, 2, 90, json.dumps({"source": "runner_poll"})),
            ("0xcandidate", 1060, 95_000.0, 80.0, 0.0, 0.0, 6, 90, json.dumps({"source": "runner_poll"})),
            ("0xcandidate", 1120, 120_000.0, 130.0, 0.0, 0.0, 8, 180, json.dumps({"source": "runner_poll"})),
            ("0xrecurlive", 1000, 250_000.0, 3.0, 4.0, 5.0, 1, 180, json.dumps({"source": "live_board"})),
            ("0xrecurlive", 2000, 90_000.0, 40.0, 80.0, 80.0, 6, 180, json.dumps({"source": "live_board"})),
            ("0xrecurlive", 2060, 140_000.0, 130.0, 130.0, 130.0, 9, 180, json.dumps({"source": "live_board"})),
            ("0xrecurblind", 1000, 220_000.0, 3.0, 4.0, 5.0, 1, 180, json.dumps({"source": "live_board"})),
            ("0xrecurblind", 2000, 95_000.0, 40.0, 80.0, 80.0, 6, None, json.dumps({"source": "runner_poll"})),
            ("0xrecurblind", 2060, 140_000.0, 130.0, 130.0, 130.0, 9, 180, json.dumps({"source": "live_board"})),
        ],
    )
    conn.execute(
        "INSERT INTO candidates_seen VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xsource:1100:REJECT",
            "ethereum",
                "0xsource",
                "0xpool-source",
                "SOURCE",
                "Source",
                1000,
                210_000.0,
            "marketCap",
            "REJECT",
            "already too extended",
            "test",
            json.dumps(
                {
                    "holder_count": 180,
                    "source_tags": ["promo", "movers"],
                    "primary_source": "promo",
                    "latest_event_type": "boost",
                    "forward_audit_action": "SOURCE_BLIND_GOLD_WATCH",
                    "report_gate_hits": ["dex_rank_m5", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                }
            ),
        ),
    )
    conn.execute(
        "INSERT INTO candidates_seen VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xcandidate:1060:REJECT",
            "ethereum",
            "0xcandidate",
            "0xpool-candidate",
            "CAND",
            "Candidate",
            1060,
            95_000.0,
            "marketCap",
            "REJECT",
            "no formal ENTER gate hit",
            "test",
            json.dumps({"holder_count": 170}),
        ),
    )
    conn.execute(
        "INSERT INTO candidates_seen VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xrecurlive:2065:REJECT",
            "ethereum",
            "0xrecurlive",
            "0xpool-recurlive",
            "RELIVE",
            "Recur Live",
            2065,
            140_000.0,
            "marketCap",
            "REJECT",
            "no formal ENTER gate hit",
            "test",
            json.dumps({"holder_count": 180}),
        ),
    )
    conn.execute(
        "INSERT INTO candidates_seen VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xrecurblind:2065:REJECT",
            "ethereum",
            "0xrecurblind",
            "0xpool-recurblind",
            "REBLIND",
            "Recur Blind",
            2065,
            140_000.0,
            "marketCap",
            "REJECT",
            "no formal ENTER gate hit",
            "test",
            json.dumps({"holder_count": 180}),
        ),
    )
    conn.commit()
    conn.close()

    rows = audit.classify_late_gold_watch_rows(
        [
            {"symbol": "SOURCE", "token_address": "0xsource"},
            {"symbol": "ALREADY", "token_address": "0xalready"},
            {"symbol": "WINDOW", "token_address": "0xwindow"},
            {"symbol": "NOGATE", "token_address": "0xnogate"},
            {"symbol": "CAND", "token_address": "0xcandidate"},
            {"symbol": "RELIVE", "token_address": "0xrecurlive"},
            {"symbol": "REBLIND", "token_address": "0xrecurblind"},
        ],
        db_path=db_path,
    )

    assert [row["classification"] for row in rows] == [
        "source_late_first_seen_after_100k",
        "first_seen_after_100pct",
        "missed_pre100_window",
        "pre100_snapshot_without_live_context",
        "missed_pre100_window",
        "missed_pre100_window",
        "pre100_snapshot_without_live_context",
    ]
    assert rows[0]["best_pre100_market_cap_usd"] is None
    assert rows[0]["first_seen_source"] == "live_board"
    assert rows[0]["first_candidate_primary_source"] == "promo"
    assert rows[0]["first_candidate_source_tags"] == ["promo", "movers"]
    assert rows[0]["first_candidate_latest_event_type"] == "boost"
    assert rows[0]["first_candidate_forward_audit_action"] == "SOURCE_BLIND_GOLD_WATCH"
    assert rows[0]["first_candidate_decision"] == "REJECT"
    assert rows[0]["first_candidate_no_alert_reason"] == "already too extended"
    assert rows[0]["first_candidate_report_gate_hits"] == ["dex_rank_m5", "LATE_GOLD_WATCH"]
    assert rows[0]["first_candidate_report_gate_source"] == "LATE_GOLD_WATCH"
    assert rows[1]["best_pre100_market_cap_usd"] is None
    assert rows[2]["best_pre100_market_cap_usd"] == 90_000.0
    assert rows[2]["best_pre100_max_change_pct"] == 80.0
    assert rows[2]["best_pre100_live_context_market_cap_usd"] == 90_000.0
    assert rows[2]["best_pre100_live_context_holder_count"] == 180
    assert rows[3]["best_pre100_market_cap_usd"] == 95_000.0
    assert rows[3]["best_pre100_source"] == "movers_poll"
    assert rows[3]["best_pre100_live_context_market_cap_usd"] is None
    assert rows[4]["best_pre100_live_context_market_cap_usd"] == 95_000.0
    assert rows[4]["best_pre100_live_context_holder_count"] == 170
    assert rows[5]["best_pre100_market_cap_usd"] == 90_000.0
    assert rows[5]["best_pre100_live_context_market_cap_usd"] == 90_000.0
    assert rows[5]["best_pre100_live_context_holder_count"] == 180
    assert rows[6]["best_pre100_market_cap_usd"] == 95_000.0
    assert rows[6]["best_pre100_live_context_market_cap_usd"] is None


def test_classify_late_gold_watch_rows_prefers_lower_market_cap_within_same_second(tmp_path) -> None:
    audit = load_audit_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE snapshots("
        "token_address TEXT, ts INTEGER, market_cap_usd REAL, "
        "price_change_m5_pct REAL, price_change_h1_pct REAL, price_change_h6_pct REAL, "
        "tx_buys_m5 INTEGER, holder_count INTEGER, raw_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE candidates_seen("
        "candidate_id TEXT PRIMARY KEY, chain TEXT NOT NULL, token_address TEXT, pair_address TEXT, "
        "symbol TEXT, token_name TEXT, seen_ts INTEGER NOT NULL, market_cap_usd REAL, market_cap_source TEXT, "
        "decision TEXT NOT NULL, no_alert_reason TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}')"
    )
    conn.executemany(
        "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("0xtie", 1000, 121_641.0, 45.18, 0.0, 0.0, 1, None, json.dumps({})),
            ("0xtie", 1000, 165_363.0, 208.0, 0.0, 0.0, 1, None, json.dumps({})),
            ("0xtie", 1000, 82_729.0, 191.0, 0.0, 0.0, 1, None, json.dumps({})),
            ("0xtie", 1060, 263_455.0, 220.0, 0.0, 0.0, 1, 274, json.dumps({"source": "live_board"})),
        ],
    )
    conn.execute(
        "INSERT INTO candidates_seen VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xtie:1065:REJECT",
            "ethereum",
            "0xtie",
            "0xpool-tie",
            "TIE",
            "Tie",
            1065,
            263_455.0,
            "marketCap",
            "REJECT",
            "no formal ENTER gate hit",
            "test",
            json.dumps({"holder_count": 274}),
        ),
    )
    conn.commit()
    conn.close()

    rows = audit.classify_late_gold_watch_rows(
        [{"symbol": "TIE", "token_address": "0xtie"}],
        db_path=db_path,
    )

    assert rows[0]["classification"] == "first_seen_after_100pct"
    assert rows[0]["first_market_cap_usd"] == 82_729.0


def test_strategy_fix_item_names_missed_pre100_windows_instead_of_stale_archangel_gap() -> None:
    audit = load_audit_module()

    item = audit.build_strategy_fix_completion_item(
        forward_gold_tokens=[],
        late_gold_watch_classification=[
            {
                "symbol": "Auda City",
                "token_address": "0xa2ed",
                "debot_url": "https://app.debot.ai/token/eth/0xa2ed",
                "classification": "missed_pre100_window",
                "best_pre100_seen_utc": "2026-04-26T09:07:17+00:00",
                "best_pre100_market_cap_usd": 70730.0,
                "first_100pct_seen_utc": "2026-04-26T09:08:18+00:00",
                "first_100k_seen_utc": "2026-04-26T09:11:59+00:00",
            },
            {
                "symbol": "HENRY",
                "token_address": "0x8fb3",
                "classification": "source_late_first_seen_after_100k",
            },
            {
                "symbol": "FUCK",
                "token_address": "0xf00",
                "classification": "pre100_snapshot_without_live_context",
                "best_pre100_seen_utc": "2026-04-26T09:06:17+00:00",
                "best_pre100_market_cap_usd": 95226.0,
            },
        ],
        counterfactual_summary={},
    )

    assert item["status"] == "monitoring_recurrence"
    assert item["evidence"]["missed_pre100_window_count"] == 1
    assert item["evidence"]["still_open_missed_pre100_window_count"] == 0
    assert item["evidence"]["missed_pre100_windows"][0]["symbol"] == "Auda City"
    assert "Auda City" in item["gap"]
    assert "Only Archangel old miss" not in item["gap"]


def test_strategy_fix_item_prioritizes_still_open_missed_pre100_windows_over_rescued_history() -> None:
    audit = load_audit_module()

    item = audit.build_strategy_fix_completion_item(
        forward_gold_tokens=[],
        late_gold_watch_classification=[
            {
                "symbol": "GM",
                "token_address": "0xgm",
                "classification": "missed_pre100_window",
                "best_pre100_live_context_seen_utc": "2026-04-26T23:08:19+00:00",
                "best_pre100_live_context_market_cap_usd": 43739.0,
                "best_pre100_live_context_holder_count": 171,
                "best_pre100_live_context_source": "live_board",
            },
            {
                "symbol": "ROG",
                "token_address": "0xrog",
                "classification": "missed_pre100_window",
                "best_pre100_live_context_seen_utc": "2026-04-27T10:54:00+00:00",
                "best_pre100_live_context_market_cap_usd": 8721.0,
                "best_pre100_live_context_holder_count": 261,
                "best_pre100_live_context_source": "live_board",
            },
        ],
        counterfactual_summary={
            "counterfactual_fixed": [
                {"token_address": "0xgm", "symbol": "GM"},
            ],
            "still_open": [
                {"token_address": "0xrog", "symbol": "ROG", "actionable": True},
            ],
        },
    )

    assert item["status"] == "in_progress"
    assert item["evidence"]["missed_pre100_window_count"] == 2
    assert item["evidence"]["rescued_missed_pre100_window_count"] == 1
    assert item["evidence"]["still_open_missed_pre100_window_count"] == 1
    assert item["evidence"]["still_open_missed_pre100_windows"][0]["symbol"] == "ROG"
    assert "ROG" in item["gap"]



def test_refresh_snapshot_replay_annotations_builds_replay_audit_and_updates_db(monkeypatch) -> None:
    audit = load_audit_module()
    calls = []

    def fake_build_current_strategy_replay_audit(*, strict_csv_path, candidates_path, source_db_path):
        calls.append(("build", str(strict_csv_path), str(candidates_path), str(source_db_path)))
        return {
            "generated_utc": "2026-04-27T13:48:00Z",
            "scope": "strict snapshot gold tokens replayed against the current live strategy",
            "strict_snapshot_gold_tokens": 29,
            "current_formal_rescued_tokens": 17,
            "current_unresolved_tokens": 12,
            "entries": [],
        }

    def fake_annotate_snapshot_achievers_current_strategy_status(*, source_db_path, audit):
        calls.append(("annotate", str(source_db_path), audit["strict_snapshot_gold_tokens"]))
        return {"ok": True, "updated_rows": 11, "db_path": str(source_db_path)}

    monkeypatch.setattr(audit, "build_current_strategy_replay_audit", fake_build_current_strategy_replay_audit, raising=False)
    monkeypatch.setattr(
        audit,
        "annotate_snapshot_achievers_current_strategy_status",
        fake_annotate_snapshot_achievers_current_strategy_status,
        raising=False,
    )

    result = audit.refresh_snapshot_replay_annotations(
        strict_csv_path="strict.csv",
        candidates_path="candidates.jsonl",
        source_db_path="dexscreen.db",
    )

    assert calls == [
        ("build", "strict.csv", "candidates.jsonl", "dexscreen.db"),
        ("annotate", "dexscreen.db", 29),
    ]
    assert result["ok"] is True
    assert result["updated_rows"] == 11
    assert result["strict_snapshot_gold_tokens"] == 29
    assert result["current_formal_rescued_tokens"] == 17
    assert result["current_unresolved_tokens"] == 12



def test_main_writes_snapshot_replay_annotation_summary_into_audit_json(tmp_path, monkeypatch) -> None:
    audit = load_audit_module()
    output_path = tmp_path / "live_goal_completion_audit.json"

    monkeypatch.setattr(audit, "OUTPUT", output_path, raising=False)
    monkeypatch.setattr(
        audit,
        "load_live_api",
        lambda: {
            "board": [],
            "runtime_status": "ok",
            "last_error": "",
            "scan_interval_sec": 60,
            "strict_outcomes": {"accuracy_status": "measured"},
            "gold_like_unalerted": [],
            "late_gold_watch": [],
            "coverage_alerts": [],
            "live_gainer_recall_counterfactual": {"still_open": [], "counterfactual_fixed": []},
        },
    )
    monkeypatch.setattr(audit, "load_observer_records", lambda: [])
    monkeypatch.setattr(audit, "load_forward_gold_tokens", lambda: [])
    monkeypatch.setattr(
        audit,
        "load_gold_hunter_refresher_status",
        lambda: {
            "pid": "",
            "alive": False,
            "pid_file": "",
            "log_path": "",
            "candidates_path": "",
            "latest_candidate_seen_utc": "",
            "latest_candidate_symbol": "",
        },
    )
    monkeypatch.setattr(audit, "load_strict_recent_alerts", lambda: [])
    monkeypatch.setattr(audit, "load_strict_outcomes_by_gate", lambda: {})
    monkeypatch.setattr(audit, "read_live_pid", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(audit, "pid_alive", lambda _pid: False)
    monkeypatch.setattr(audit, "classify_late_gold_watch_rows", lambda rows: [])
    monkeypatch.setattr(
        audit,
        "refresh_snapshot_replay_annotations",
        lambda **_kwargs: {
            "ok": True,
            "updated_rows": 9,
            "strict_snapshot_gold_tokens": 29,
            "current_formal_rescued_tokens": 17,
            "current_unresolved_tokens": 12,
        },
        raising=False,
    )

    audit.main()

    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["snapshot_replay_annotation"]["ok"] is True
    assert payload["snapshot_replay_annotation"]["updated_rows"] == 9
    assert payload["snapshot_replay_annotation"]["strict_snapshot_gold_tokens"] == 29



def test_build_late_gold_watch_counterfactual_summary_marks_rescued_and_still_open(tmp_path, monkeypatch) -> None:
    audit = load_audit_module()
    candidates_path = tmp_path / "candidates_seen.jsonl"
    db_path = tmp_path / "dexscreen.db"
    candidates_path.write_text("", encoding="utf-8")
    db_path.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        audit.replay_audit,
        "load_candidate_histories",
        lambda **_kwargs: {
            "0xgm": [{"seen_ts": 1000}],
            "0xtoasty": [{"seen_ts": 1100}],
        },
        raising=False,
    )

    def fake_replay(miss_row, *, history_rows, source_db_path, current_ts):
        token = str(miss_row.get("token_address") or "").lower()
        if token == "0xgm":
            return {
                "symbol": "GM",
                "token_address": token,
                "bucket": "late_without_preholder",
                "rescued": True,
                "rescue_alert_detector": "ENTER_100",
                "rescue_alert_market_cap_usd": 43739.0,
            }
        return {
            "symbol": "TOASTY",
            "token_address": token,
            "bucket": "pre_holder_then_late",
            "rescued": False,
        }

    monkeypatch.setattr(audit, "_replay_live_gainer_recall_miss_counterfactual", fake_replay, raising=False)
    monkeypatch.setattr(
        audit,
        "_classify_live_gainer_recall_still_open_entry",
        lambda entry, **_kwargs: {**entry, "actionable": True, "root_cause": "pre_holder_then_late_not_rescued"},
        raising=False,
    )

    summary = audit.build_late_gold_watch_counterfactual_summary(
        [
            {"symbol": "GM", "token_address": "0xgm", "classification": "missed_pre100_window"},
            {"symbol": "TOASTY", "token_address": "0xtoasty", "classification": "pre100_snapshot_without_live_context"},
        ],
        candidates_path=candidates_path,
        source_db_path=db_path,
        current_ts=1234,
    )

    assert summary["ok"] is True
    assert summary["rescued_count"] == 1
    assert summary["still_open_count"] == 1
    assert summary["rescued"][0]["token_address"] == "0xgm"
    assert summary["still_open"][0]["token_address"] == "0xtoasty"
    assert summary["by_token"]["0xgm"]["counterfactual_state"] == "rescued"
    assert summary["by_token"]["0xtoasty"]["counterfactual_state"] == "still_open"



def test_strategy_fix_item_uses_late_gold_watch_counterfactual_to_mark_rescued_missed_pre100_windows() -> None:
    audit = load_audit_module()

    item = audit.build_strategy_fix_completion_item(
        forward_gold_tokens=[],
        late_gold_watch_classification=[
            {
                "symbol": "GM",
                "token_address": "0xgm",
                "classification": "missed_pre100_window",
                "best_pre100_live_context_seen_utc": "2026-04-26T23:08:19+00:00",
                "best_pre100_live_context_market_cap_usd": 43739.0,
                "best_pre100_live_context_holder_count": 171,
                "best_pre100_live_context_source": "live_board",
            },
            {
                "symbol": "ROG",
                "token_address": "0xrog",
                "classification": "missed_pre100_window",
                "best_pre100_live_context_seen_utc": "2026-04-27T10:54:00+00:00",
                "best_pre100_live_context_market_cap_usd": 8721.0,
                "best_pre100_live_context_holder_count": 261,
                "best_pre100_live_context_source": "live_board",
            },
        ],
        late_gold_watch_counterfactual={
            "rescued": [
                {"token_address": "0xgm", "symbol": "GM"},
                {"token_address": "0xrog", "symbol": "ROG"},
            ],
            "still_open": [],
            "by_token": {
                "0xgm": {"counterfactual_state": "rescued"},
                "0xrog": {"counterfactual_state": "rescued"},
            },
        },
        counterfactual_summary={},
    )

    assert item["status"] == "monitoring_recurrence"
    assert item["evidence"]["missed_pre100_window_count"] == 2
    assert item["evidence"]["rescued_missed_pre100_window_count"] == 2
    assert item["evidence"]["unmapped_missed_pre100_window_count"] == 0
    assert item["evidence"]["rescued_missed_pre100_windows"][0]["counterfactual_state"] == "rescued"



def test_late_gold_watch_item_prefers_late_gold_watch_counterfactual_for_still_open_actionable_late_count() -> None:
    audit = load_audit_module()

    item = audit.build_late_gold_watch_completion_item(
        [{"symbol": "TOASTY", "token_address": "0xtoasty"}],
        latest_observer_count=3,
        late_gold_watch_classification=[
            {
                "symbol": "TOASTY",
                "token_address": "0xtoasty",
                "classification": "pre100_snapshot_without_live_context",
                "best_pre100_live_context_market_cap_usd": None,
                "best_pre100_live_context_holder_count": None,
            }
        ],
        late_gold_watch_counterfactual={
            "still_open": [
                {"token_address": "0xtoasty", "symbol": "TOASTY", "actionable": True},
            ],
            "rescued": [],
            "by_token": {"0xtoasty": {"counterfactual_state": "still_open", "actionable": True}},
        },
        counterfactual_summary={"still_open": []},
    )

    assert item["status"] == "active_tripwire"
    assert item["evidence"]["still_open_actionable_late_count"] == 1
    assert item["evidence"]["still_open_actionable_late_samples"][0]["symbol"] == "TOASTY"
