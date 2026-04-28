import sqlite3
from pathlib import Path

from dexscreen.backtest_report_runs import (
    backfill_report_run_alerts,
    build_enter_100_promotion_summary,
    iter_report_run_candidates,
    load_report_run_candidate,
    recommend_precision_momentum_overlay,
    recommend_precision_runtime_expansion,
)


def _backup_sqlite_db(src: Path, dst: Path) -> None:
    src_conn = sqlite3.connect(src)
    try:
        dst_conn = sqlite3.connect(dst)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def test_load_report_run_candidate_prefers_initial_capture_fields_for_real_ignition_run() -> None:
    run_dir = Path("data/promo_report_runs/1777117131-HAM-0x2238796f")

    candidate = load_report_run_candidate(run_dir)

    assert candidate is not None
    assert candidate["gate_source"] == "dex_ignition"
    assert candidate["trigger_ts"] == 1777117077
    assert candidate["pair_address"] == "0x480994d1c15b8ea73c5a1fd8230df921f7b4c8db"
    assert candidate["market_cap_usd"] == 18406.0
    assert candidate["liquidity_usd"] == 26159.03
    assert candidate["m5_change_pct"] == 15.28
    assert candidate["m5_buys"] == 5
    assert candidate["kols"] == 1


def test_load_report_run_candidate_uses_real_pair_payload_to_infer_mover_gate() -> None:
    run_dir = Path("data/promo_report_runs/1777036746-UNI-0x03054942")

    candidate = load_report_run_candidate(run_dir)

    assert candidate is not None
    assert candidate["gate_source"] == "dex_mover_1m"
    assert candidate["trigger_ts"] == 1777036712
    assert candidate["pair_address"] == "0x5e35e8636be0fbc84a2cf0a07da7208bc0c59227"
    assert candidate["market_cap_usd"] == 21181.0
    assert candidate["one_minute_diff_pct"] == 143.56025758969642
    assert candidate["m5_change_pct"] == 138.0
    assert candidate["m5_buys"] == 15
    assert candidate["kols"] == 4


def test_iter_report_run_candidates_deduplicates_same_pair_and_trigger() -> None:
    candidates = iter_report_run_candidates("data/promo_report_runs")
    event_keys = [
        (str(row.get("gate_source") or ""), str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0))
        for row in candidates
    ]

    assert len(event_keys) == len(set(event_keys))


def test_backfill_report_run_alerts_reports_precision_gate_comparison(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    comparison = result["ignition_gate_comparison"]
    legacy = comparison["legacy"]
    precision = comparison["precision"]
    delta = comparison["precision_vs_legacy"]

    assert legacy["total"] > precision["total"] > 0
    assert legacy["completed"] >= precision["completed"] > 0
    assert legacy["hits"] >= precision["hits"] > 0
    assert precision["hit_rate_pct"] > legacy["hit_rate_pct"]
    assert delta["candidate_reduction_pct"] > 0
    assert delta["hit_rate_pct_delta"] > 0


def test_backfill_report_run_alerts_reports_precision_capture_gate_comparison(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["ignition_gate_comparison"]["precision"]
    comparison = result["precision_capture_gate_comparison"]
    capture = comparison["capture"]
    combined = comparison["precision_plus_capture"]
    delta = comparison["capture_vs_precision"]

    assert capture["completed"] >= 2
    assert capture["hits"] > 0
    assert combined["completed"] > baseline["completed"]
    assert combined["hits"] > baseline["hits"]
    assert delta["added_completed"] > 0
    assert delta["added_hits"] > 0
    assert delta["added_completed"] == capture["completed"]
    assert delta["added_hits"] == capture["hits"]
    assert delta["added_misses"] == capture["misses"]
    assert delta["combined_hit_rate_pct_delta"] == round(combined["hit_rate_pct"] - baseline["hit_rate_pct"], 2)


def test_backfill_report_run_alerts_reports_runtime_success_coverage_audit(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    audit = result["runtime_success_coverage_audit"]

    assert audit["total_ignition_successes"] > 0
    assert audit["covered_successes"] > 0
    assert audit["cover_rate_pct"] > 0
    assert audit["precision_successes"] > 0
    assert audit["uncovered_successes"] >= 0
    assert isinstance(audit["uncovered_top"], list)


def test_backfill_report_run_alerts_reports_uncovered_shadow_candidates(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    top = result["runtime_uncovered_shadow_candidates_top"]
    recommended = result["recommended_runtime_uncovered_shadow_candidate"]

    assert len(top) > 0
    assert top[0]["completed"] >= 2
    assert top[0]["hits"] >= 2
    assert top[0]["misses"] == 0
    assert isinstance(top[0]["sample_symbols"], list)
    assert top[0]["window_stats"]["recent_20"]["completed"] >= 0
    assert top[0]["window_stats"]["older_half"]["completed"] >= 0
    assert recommended == {} or (
        recommended["hits"] >= 3
        and recommended["misses"] == 0
        and recommended["window_stats"]["recent_20"]["hits"] > 0
    )


def test_backfill_report_run_alerts_generates_precision_profile_sweep(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["ignition_gate_comparison"]["precision"]
    recommended = result["recommended_precision_profile"]

    assert len(result["precision_profile_sweep_top"]) > 0
    assert result["precision_profile_sweep_top"][0]["completed"] >= 6
    assert result["precision_profile_sweep_top"][0]["m5_min"] >= 150.0
    assert recommended["completed"] >= 6
    assert recommended["mc_max"] <= 20_000.0
    assert recommended["m5_min"] >= 150.0
    assert recommended["m5_buys_min"] == 2
    assert recommended["hit_rate_pct"] >= baseline["hit_rate_pct"]


def test_backfill_report_run_alerts_generates_precision_momentum_overlay(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["ignition_gate_comparison"]["precision"]
    overlay = result["recommended_precision_momentum_overlay"]
    top_overlay = result["precision_momentum_overlay_top"][0]

    assert len(result["precision_momentum_overlay_top"]) > 0
    if overlay:
        assert overlay["one_minute_diff_min"] >= 20.0
        assert overlay["completed"] >= 2
        assert overlay["hit_rate_pct"] > baseline["hit_rate_pct"]
    else:
        assert top_overlay["hit_rate_pct"] <= baseline["hit_rate_pct"]


def test_enter_100_promotion_requires_min_sample_and_zero_misses() -> None:
    summary = build_enter_100_promotion_summary(
        {
            "precision_momentum_overlay": [
                {"completed": 5, "hits": 5, "misses": 0, "hit_rate_pct": 100.0, "m5_min": 30.0},
                {"completed": 3, "hits": 3, "misses": 0, "hit_rate_pct": 100.0, "m5_min": 60.0},
                {"completed": 8, "hits": 7, "misses": 1, "hit_rate_pct": 87.5, "m5_min": 90.0},
            ],
            "runtime_expansion": [
                {"completed": 6, "hits": 6, "misses": 0, "hit_rate_pct": 100.0, "branch_key": "recent_combo"},
            ],
        },
        min_completed=5,
    )

    assert summary["min_completed"] == 5
    assert len(summary["approved"]) == 2
    assert summary["recommended"]["source_system"] == "runtime_expansion"
    assert summary["recommended"]["alert_action"] == "ENTER_100"
    assert summary["recommended"]["completed"] == 6
    assert summary["shadow_100_under_sample"][0]["completed"] == 3


def test_backfill_report_run_alerts_promotes_enter_100_candidate(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    promotion = result["enter_100_promotion"]
    recommended = promotion["recommended"]

    assert promotion["min_completed"] == 5
    assert len(promotion["approved"]) > 0
    assert recommended["alert_action"] == "ENTER_100"
    assert recommended["completed"] >= 5
    assert recommended["misses"] == 0
    assert recommended["hit_rate_pct"] == 100.0


def test_recommend_precision_momentum_overlay_requires_hit_rate_lift() -> None:
    sweep = [
        {"one_minute_diff_min": 20.0, "m5_min": 30.0, "m5_buys_min": 2, "completed": 5, "hit_rate_pct": 90.0},
        {"one_minute_diff_min": 30.0, "m5_min": 45.0, "m5_buys_min": 2, "completed": 4, "hit_rate_pct": 88.0},
    ]

    assert recommend_precision_momentum_overlay(sweep, baseline={"hit_rate_pct": 90.0}) == {}
    assert recommend_precision_momentum_overlay(sweep, baseline={"hit_rate_pct": 89.0}) == sweep[0]


def test_backfill_report_run_alerts_generates_precision_runtime_expansion_preview(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["ignition_gate_comparison"]["precision"]
    expansion = result["recommended_precision_runtime_expansion"]
    top = result["precision_runtime_expansion_top"][0]

    assert len(result["precision_runtime_expansion_top"]) > 0
    assert top["completed"] > baseline["completed"]
    assert top["hits"] > baseline["hits"]
    assert top["added_hits"] > 0
    assert top["hit_rate_pct"] >= baseline["hit_rate_pct"]
    assert top["window_stats"]["recent_20"]["completed"] >= 0
    assert top["window_stats"]["older_half"]["added_hits"] >= 0
    if expansion:
        assert expansion["window_stats"]["recent_20"]["added_hits"] > 0
    else:
        assert top["window_stats"]["recent_20"]["added_hits"] == 0


def test_recommend_precision_runtime_expansion_requires_recent_added_hits() -> None:
    baseline = {"completed": 10, "hits": 9, "hit_rate_pct": 90.0}
    sweep = [
        {
            "branch_key": "older_only_combo",
            "completed": 12,
            "hits": 11,
            "hit_rate_pct": 91.67,
            "window_stats": {
                "recent_20": {"added_hits": 0},
                "newer_half": {"added_hits": 0},
            },
        }
    ]

    assert recommend_precision_runtime_expansion(sweep, baseline) == {}


def test_recommend_precision_runtime_expansion_accepts_recent_gain() -> None:
    baseline = {"completed": 10, "hits": 9, "hit_rate_pct": 90.0}
    candidate = {
        "branch_key": "recent_gain_combo",
        "completed": 12,
        "hits": 11,
        "hit_rate_pct": 91.67,
        "window_stats": {
            "recent_20": {"added_hits": 1},
            "newer_half": {"added_hits": 1},
        },
    }

    assert recommend_precision_runtime_expansion([candidate], baseline) == candidate


def test_backfill_report_run_alerts_generates_precision_next_step_preview(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["recommended_precision_profile"]
    next_step = result["recommended_precision_next_step"]

    if next_step:
        assert next_step["completed"] >= 6
        assert next_step["hit_rate_pct"] > baseline["hit_rate_pct"]
        assert (
            next_step["mc_max"] < baseline["mc_max"]
            or next_step["m5_min"] > baseline["m5_min"]
            or next_step["m5_buys_min"] > baseline["m5_buys_min"]
            or next_step["kols_min"] > baseline["kols_min"]
            or next_step["one_minute_diff_min"] > baseline["one_minute_diff_min"]
        )


def test_backfill_report_run_alerts_generates_precision_runtime_next_step_preview(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
    )

    baseline = result["recommended_precision_profile"]
    next_step = result["recommended_precision_runtime_next_step"]

    if next_step:
        assert next_step["hit_rate_pct"] > baseline["hit_rate_pct"]
        assert next_step["completed"] >= 6
        assert next_step["gate_logic"] == "m5_or_one_minute_diff"
        assert (
            next_step["m5_min"] > baseline["m5_min"]
            or next_step["one_minute_diff_min"] > baseline["one_minute_diff_min"]
        )


def test_backfill_report_run_alerts_generates_real_summary_and_sweep(tmp_path) -> None:
    src_db = Path("dexscreen/output/dexscreen.db")
    db_path = tmp_path / "dexscreen.db"
    _backup_sqlite_db(src_db, db_path)
    output_path = tmp_path / "backtest.json"

    result = backfill_report_run_alerts(
        report_run_root="data/promo_report_runs",
        db_path=db_path,
        output_path=output_path,
    )

    assert result["candidate_alerts"] > 100
    assert result["summary"]["total_alerts"] > 100
    assert "one_minute_diff_pct_min" in result["summary"]["threshold_suggestions"]
    assert len(result["ignition_profile_sweep_top"]) > 0
    assert result["ignition_profile_sweep_top"][0]["completed"] >= 15
    assert output_path.exists()
