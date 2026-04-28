import json

from dexscreen.gold_hunter import export_gold_hunter_state
from dexscreen.store import DexscreenStore
from dexscreen.tests.gold_hunter_support import insert_snapshot, jsonl


def test_export_gold_hunter_state_refreshes_due_formal_6h_outcomes_without_live_board_row(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    store = DexscreenStore(db_path)
    token = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pool = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    trigger_ts = 1_000
    current_ts = trigger_ts + 21_600 + 60

    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=trigger_ts,
        market_cap_usd=10_000.0,
        payload={"symbol": "STALE", "holder_count": 150},
    )
    insert_snapshot(store, pool=pool, token=token, ts=trigger_ts, market_cap=10_000.0, holder_count=150)
    insert_snapshot(store, pool=pool, token=token, ts=trigger_ts + 300, market_cap=9_500.0, holder_count=150)

    export_gold_hunter_state(
        {
            "runtime_status": "ok",
            "last_error": "",
            "last_refresh_at": current_ts,
            "next_refresh_at": current_ts + 60,
            "scan_interval_sec": 60,
            "board": [],
            "live_gainer_recall": {"misses": []},
            "late_gold_watch": [],
            "gold_like_unalerted": [],
        },
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=current_ts,
    )

    row = store.db.execute(
        "SELECT status, status_6h, gain_pct_6h, evaluated_at_ts_6h "
        "FROM alert_outcomes WHERE detector='ENTER_100' AND pool_address=? AND trigger_ts=?",
        (pool, trigger_ts),
    ).fetchone()
    assert row is not None
    assert row["status"] == "miss_100"
    assert row["status_6h"] == "miss_100"
    assert row["gain_pct_6h"] == 0.0
    assert row["evaluated_at_ts_6h"] == current_ts

def test_export_gold_hunter_state_counts_only_recall_misses_that_reach_formal_tp_multiple(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    DexscreenStore(db_path).db.close()

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": 5_000,
        "next_refresh_at": 5_060,
        "scan_interval_sec": 60,
        "board": [],
        "late_gold_watch": [],
        "gold_like_unalerted": [],
        "live_gainer_recall": {
            "misses": [
                {
                    "symbol": "VALID",
                    "token_address": "0x7777777777777777777777777777777777777777",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "status": "miss_no_alert",
                },
                {
                    "symbol": "ALREADYUP",
                    "token_address": "0x8888888888888888888888888888888888888888",
                    "first_snapshot_ts": 1_100,
                    "first_snapshot_market_cap_usd": 180_000.0,
                    "reference_market_cap_usd": 180_000.0,
                    "status": "miss_no_alert",
                },
            ]
        },
    }

    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=5_000,
    )

    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["fn_count"] == 1

    fn_rows = jsonl(tmp_path / "gold_hunter" / "fn_review.jsonl")
    assert [row["symbol"] for row in fn_rows] == ["VALID"]
    assert fn_rows[0]["would_have_hit"] == "1h_2x_or_6h_6x"


def test_export_gold_hunter_state_exposes_actionable_vs_unactionable_live_fn_counts(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    DexscreenStore(db_path).db.close()

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": 5_000,
        "next_refresh_at": 5_060,
        "scan_interval_sec": 60,
        "board": [],
        "late_gold_watch": [],
        "gold_like_unalerted": [],
        "live_gainer_recall": {
            "misses": [
                {
                    "symbol": "RAWFN",
                    "token_address": "0x7777777777777777777777777777777777777777",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "status": "miss_no_alert",
                }
            ]
        },
        "live_gainer_recall_counterfactual": {
            "ok": True,
            "still_open": [
                {
                    "symbol": "RAWFN",
                    "token_address": "0x7777777777777777777777777777777777777777",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "status": "miss_no_alert",
                    "actionable": False,
                    "root_cause": "unactionable_source_late_above_continuation_range",
                }
            ],
        },
    }

    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=5_000,
    )

    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["fn_count"] == 1
    assert metrics["fn_count_raw_recall"] == 1
    assert metrics["fn_count_actionable_live"] == 0
    assert metrics["fn_count_unactionable_live"] == 1
    assert metrics["fn_count_rescued_by_current_strategy"] == 0

    fn_rows = jsonl(tmp_path / "gold_hunter" / "fn_review.jsonl")
    assert fn_rows[0]["current_strategy_status"] == "still_open"
    assert fn_rows[0]["actionable"] is False
    assert fn_rows[0]["root_cause"] == "unactionable_source_late_above_continuation_range"

    achievers = jsonl(tmp_path / "gold_hunter" / "achievers_seen.jsonl")
    assert achievers[0]["current_strategy_status"] == "still_open"
    assert achievers[0]["actionable"] is False
    assert achievers[0]["root_cause"] == "unactionable_source_late_above_continuation_range"
    db_row = DexscreenStore(db_path).db.execute(
        "SELECT current_strategy_status, actionable, root_cause "
        "FROM achievers_seen WHERE token_address=?",
        ("0x7777777777777777777777777777777777777777",),
    ).fetchone()
    assert tuple(db_row) == ("still_open", 0, "unactionable_source_late_above_continuation_range")


def test_export_gold_hunter_state_marks_raw_fn_already_rescued_by_current_strategy(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    DexscreenStore(db_path).db.close()

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": 5_000,
        "next_refresh_at": 5_060,
        "scan_interval_sec": 60,
        "board": [],
        "late_gold_watch": [],
        "gold_like_unalerted": [],
        "live_gainer_recall": {
            "misses": [
                {
                    "symbol": "RESCUED",
                    "token_address": "0x8888888888888888888888888888888888888888",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "status": "miss_no_alert",
                }
            ]
        },
        "live_gainer_recall_counterfactual": {
            "ok": True,
            "counterfactual_fixed": [
                {
                    "symbol": "RESCUED",
                    "token_address": "0x8888888888888888888888888888888888888888",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "raw_status": "miss_no_alert",
                    "bucket": "late_without_preholder",
                    "first_reason": "LATE_GOLD_WATCH",
                    "rescue_alert_detector": "ENTER_100",
                }
            ],
            "still_open": [],
        },
    }

    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=5_000,
    )

    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["fn_count_raw_recall"] == 1
    assert metrics["fn_count_actionable_live"] == 0
    assert metrics["fn_count_unactionable_live"] == 0
    assert metrics["fn_count_rescued_by_current_strategy"] == 1

    fn_rows = jsonl(tmp_path / "gold_hunter" / "fn_review.jsonl")
    assert fn_rows[0]["current_strategy_status"] == "rescued"
    assert fn_rows[0]["actionable"] is False
    assert fn_rows[0]["root_cause"] == "current_strategy_rescued"

    achievers = jsonl(tmp_path / "gold_hunter" / "achievers_seen.jsonl")
    assert achievers[0]["current_strategy_status"] == "rescued"
    assert achievers[0]["actionable"] is False
    assert achievers[0]["root_cause"] == "current_strategy_rescued"
    db_row = DexscreenStore(db_path).db.execute(
        "SELECT current_strategy_status, actionable, root_cause "
        "FROM achievers_seen WHERE token_address=?",
        ("0x8888888888888888888888888888888888888888",),
    ).fetchone()
    assert tuple(db_row) == ("rescued", 0, "current_strategy_rescued")


def test_export_gold_hunter_state_merges_existing_fn_review_rows_by_fn_id(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    DexscreenStore(db_path).db.close()
    output_dir = tmp_path / "gold_hunter"
    output_dir.mkdir()
    (output_dir / "fn_review.jsonl").write_text(
        json.dumps(
            {
                "fn_id": "0x9999999999999999999999999999999999999999:1000:1h_2x_or_6h_6x",
                "token_address": "0x9999999999999999999999999999999999999999",
                "symbol": "LEGACY",
                "best_possible_alert_ts": 1000,
                "MC_at_possible_alert": 10_000.0,
                "future_peak_mc": 30_000.0,
                "would_have_hit": "1h_2x_or_6h_6x",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": 5_000,
        "next_refresh_at": 5_060,
        "scan_interval_sec": 60,
        "board": [],
        "late_gold_watch": [],
        "gold_like_unalerted": [],
        "live_gainer_recall": {
            "misses": [
                {
                    "symbol": "LEGACY",
                    "token_address": "0x9999999999999999999999999999999999999999",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "status": "miss_no_alert",
                }
            ]
        },
        "live_gainer_recall_counterfactual": {
            "ok": True,
            "counterfactual_fixed": [
                {
                    "symbol": "LEGACY",
                    "token_address": "0x9999999999999999999999999999999999999999",
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_market_cap_usd": 10_000.0,
                    "reference_market_cap_usd": 30_000.0,
                    "raw_status": "miss_no_alert",
                    "bucket": "late_without_preholder",
                    "first_reason": "LATE_GOLD_WATCH",
                    "rescue_alert_detector": "ENTER_100",
                }
            ],
            "still_open": [],
        },
    }

    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=output_dir,
        current_ts=5_000,
    )

    fn_rows = jsonl(output_dir / "fn_review.jsonl")
    assert len(fn_rows) == 1
    assert fn_rows[0]["symbol"] == "LEGACY"
    assert fn_rows[0]["current_strategy_status"] == "rescued"
    assert fn_rows[0]["actionable"] is False
    assert fn_rows[0]["root_cause"] == "current_strategy_rescued"

def test_export_gold_hunter_state_does_not_regress_settled_formal_alert_when_live_state_is_stale(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    store = DexscreenStore(db_path)
    token = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pool = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    trigger_ts = 1_000
    settled_ts = trigger_ts + 21_600 + 60
    stale_ts = trigger_ts + 3_600

    store.record_alert(
        detector="ENTER_100",
        pool_address=pool,
        token_address=token,
        trigger_ts=trigger_ts,
        market_cap_usd=10_000.0,
        payload={"symbol": "STALE", "holder_count": 150},
    )
    insert_snapshot(store, pool=pool, token=token, ts=trigger_ts, market_cap=10_000.0, holder_count=150)
    insert_snapshot(store, pool=pool, token=token, ts=trigger_ts + 300, market_cap=9_500.0, holder_count=150)

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": settled_ts,
        "next_refresh_at": settled_ts + 60,
        "scan_interval_sec": 60,
        "board": [],
        "live_gainer_recall": {"misses": []},
        "late_gold_watch": [],
        "gold_like_unalerted": [],
    }
    output_dir = tmp_path / "gold_hunter"
    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=output_dir,
        current_ts=settled_ts,
    )

    live_state["last_refresh_at"] = stale_ts
    live_state["next_refresh_at"] = stale_ts + 60
    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=output_dir,
    )

    state = json.loads((output_dir / "state.json").read_text(encoding="utf-8"))
    metrics = json.loads((output_dir / "metrics.json").read_text(encoding="utf-8"))
    row = store.db.execute(
        "SELECT status_6h, evaluated_at_ts_6h "
        "FROM alert_outcomes WHERE detector='ENTER_100' AND pool_address=? AND trigger_ts=?",
        (pool, trigger_ts),
    ).fetchone()

    assert state["last_tick_ts"] == settled_ts
    assert state["open_alerts"] == 0
    assert metrics["open_alerts"] == 0
    assert metrics["settled_fp"] == 1
    assert jsonl(output_dir / "alerts_open.jsonl") == []
    assert jsonl(output_dir / "alerts_settled.jsonl")[0]["symbol"] == "STALE"
    assert row["status_6h"] == "miss_100"
    assert row["evaluated_at_ts_6h"] == settled_ts
