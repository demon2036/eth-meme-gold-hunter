import json
import sqlite3

from dexscreen.gold_hunter import _persist_goal_ledgers_to_db, export_gold_hunter_state
from dexscreen.store import DexscreenStore
from dexscreen.tests.gold_hunter_support import insert_snapshot, jsonl


def test_export_gold_hunter_state_writes_goal_contract_from_real_state_and_db(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    store = DexscreenStore(db_path)
    hit_token = "0x1111111111111111111111111111111111111111"
    hit_pool = "0x2222222222222222222222222222222222222222"
    open_token = "0x3333333333333333333333333333333333333333"
    open_pool = "0x4444444444444444444444444444444444444444"

    store.record_alert(
        detector="ENTER_100",
        pool_address=hit_pool,
        token_address=hit_token,
        trigger_ts=1_000,
        market_cap_usd=10_000.0,
        payload={"symbol": "HIT", "holder_count": 150, "m5_change_pct": 90.0, "one_minute_diff_pct": 55.0},
    )
    insert_snapshot(store, pool=hit_pool, token=hit_token, ts=1_000, market_cap=10_000.0, holder_count=150)
    insert_snapshot(store, pool=hit_pool, token=hit_token, ts=1_200, market_cap=25_000.0, holder_count=150)
    store.record_alert(
        detector="ENTER_100",
        pool_address=open_pool,
        token_address=open_token,
        trigger_ts=2_000,
        market_cap_usd=20_000.0,
        payload={"symbol": "OPEN", "holder_count": 80, "m5_change_pct": 70.0, "one_minute_diff_pct": 60.0},
    )
    insert_snapshot(store, pool=open_pool, token=open_token, ts=2_000, market_cap=20_000.0, holder_count=80)
    insert_snapshot(store, pool=open_pool, token=open_token, ts=2_100, market_cap=24_000.0, holder_count=80)

    live_state = {
        "runtime_status": "ok",
        "last_error": "",
        "last_refresh_at": 2_200,
        "next_refresh_at": 2_260,
        "scan_interval_sec": 60,
        "strict_outcomes": {"total_alerts": 2, "completed_alerts": 1, "hit_alerts": 1, "gold_dog_hit_alerts": 0},
        "live_gainer_recall": {
            "misses": [
                {
                    "symbol": "MISS",
                    "token_address": "0x5555555555555555555555555555555555555555",
                    "pair_address": "0x9999999999999999999999999999999999999999",
                    "first_snapshot_ts": 1_900,
                    "first_snapshot_market_cap_usd": 14_000.0,
                    "reference_peak_ts": 2_150,
                    "reference_market_cap_usd": 140_000.0,
                    "status": "miss_no_alert",
                    "reason": "no formal alert before reference peak",
                }
            ]
        },
        "late_gold_watch": [
            {
                "symbol": "LATE",
                "token_address": "0x6666666666666666666666666666666666666666",
                "market_cap_usd": 150_000.0,
                "h1_change_pct": 180.0,
                "holder_count": 140,
                "enter_100_blockers": ["market_cap_usd_gt_12000"],
            }
        ],
        "gold_like_unalerted": [],
        "board": [
            {
                "token_address": open_token,
                "pair_address": open_pool,
                "symbol": "OPEN",
                "name": "Open",
                "market_cap_usd": 24_000.0,
                "price_usd": 0.0012,
                "liquidity_usd": 12_500.0,
                "m5_change_pct": 70.0,
                "h1_change_pct": 90.0,
                "h6_change_pct": 90.0,
                "m5_buys": 7,
                "holder_count": 80,
                "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
                "primary_source": "board_rank",
                "latest_event_type": "dex_rank_h6",
                "report_gate_source": "SHADOW_M5_120",
                "report_gate_hits": ["dex_rank_m5", "SHADOW_M5_120"],
                "forward_audit_action": "SHADOW_M5_120",
                "enter_100_blockers": ["holder_count_lte_100"],
                "source_tags": ["board_rank"],
                "raw": {"chainId": "ethereum"},
            }
        ],
    }

    result = export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=2_200,
    )

    assert result["ok"] is True
    required = {
        "state.json",
        "strategy.md",
        "alerts_open.jsonl",
        "alerts_settled.jsonl",
        "achievers_seen.jsonl",
        "snapshot_gold_alerts.jsonl",
        "candidates_seen.jsonl",
        "fn_review.jsonl",
        "metrics.json",
        "strategy_changelog.md",
    }
    assert required <= {path.name for path in (tmp_path / "gold_hunter").iterdir()}

    state = json.loads((tmp_path / "gold_hunter" / "state.json").read_text(encoding="utf-8"))
    assert state["last_tick_ts"] == 2_200
    assert state["open_alerts"] == 1
    assert state["pending_candidates"] == 1
    assert state["next_tick_due_ts"] == 2_260

    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["total_formal_alerts"] == 2
    assert metrics["open_alerts"] == 1
    assert metrics["settled_tp"] == 1
    assert metrics["settled_fp"] == 0
    assert metrics["price_precision"] == 1.0
    assert metrics["gold_precision"] == 0.0
    assert metrics["fn_count"] == 1
    assert metrics["late_alert_count"] == 1
    assert metrics["achievers_seen_count"] == 2
    assert metrics["achievers_covered_count"] == 1
    assert metrics["achiever_coverage_rate"] == 0.5
    assert metrics["candidates_seen_last_24h"] == 1

    open_alerts = jsonl(tmp_path / "gold_hunter" / "alerts_open.jsonl")
    assert [row["symbol"] for row in open_alerts] == ["OPEN"]
    assert open_alerts[0]["chain"] == "ethereum"
    assert open_alerts[0]["decision"] == "ENTER_100"
    assert open_alerts[0]["MC_at_alert"] == 20_000.0

    settled = jsonl(tmp_path / "gold_hunter" / "alerts_settled.jsonl")
    assert [row["symbol"] for row in settled] == ["HIT"]
    assert settled[0]["result"] == "TP"
    assert settled[0]["tp_path"] == "1h_2x"
    assert settled[0]["gain_1h_pct"] == 150.0
    assert settled[0]["features_at_alert"]["holder_count"] == 150

    seen = jsonl(tmp_path / "gold_hunter" / "candidates_seen.jsonl")
    assert seen[0]["chain"] == "ethereum"
    assert seen[0]["decision"] == "SHADOW"
    assert seen[0]["no_alert_reason"] == "holder_count_lte_100"
    assert seen[0]["strategy_version"] == metrics["strategy_version"]
    assert seen[0]["source_tags"] == ["board_rank"]
    assert seen[0]["primary_source"] == "board_rank"
    assert seen[0]["latest_event_type"] == "dex_rank_h6"
    assert seen[0]["report_gate_hits"] == ["dex_rank_m5", "SHADOW_M5_120"]
    assert seen[0]["report_gate_source"] == "SHADOW_M5_120"
    assert seen[0]["forward_audit_action"] == "SHADOW_M5_120"
    assert seen[0]["debot_url"] == f"https://app.debot.ai/token/eth/{open_token}"

    fn_rows = jsonl(tmp_path / "gold_hunter" / "fn_review.jsonl")
    assert {row["symbol"] for row in fn_rows} == {"MISS"}
    assert fn_rows[0]["would_have_hit"] == "1h_2x_or_6h_6x"

    achievers = jsonl(tmp_path / "gold_hunter" / "achievers_seen.jsonl")
    assert {row["coverage_status"] for row in achievers} == {"covered", "FN"}
    covered = next(row for row in achievers if row["coverage_status"] == "covered")
    assert covered["symbol"] == "HIT"
    assert covered["covered_by_alert_id"] == "ENTER_100:0x2222222222222222222222222222222222222222:1000"
    assert covered["reference_mc"] == 10_000.0
    assert covered["hit_path"] == "1h_2x"
    missed = next(row for row in achievers if row["coverage_status"] == "FN")
    assert missed["symbol"] == "MISS"
    assert missed["pair_address"] == "0x9999999999999999999999999999999999999999"
    assert missed["reference_mc"] == 14_000.0
    assert missed["peak_mc_1h"] == 140_000.0

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    candidate_row = conn.execute("SELECT * FROM candidates_seen ORDER BY seen_ts, pair_address").fetchone()
    assert candidate_row is not None
    assert candidate_row["symbol"] == "OPEN"
    assert candidate_row["decision"] == "SHADOW"
    assert candidate_row["strategy_version"] == metrics["strategy_version"]
    db_achievers = conn.execute("SELECT * FROM achievers_seen ORDER BY coverage_status, symbol").fetchall()
    assert len(db_achievers) == 2
    assert {row["coverage_status"] for row in db_achievers} == {"covered", "FN"}
    assert {row["symbol"] for row in db_achievers} == {"HIT", "MISS"}

    assert "market_cap_usd_gt_12000" in (tmp_path / "gold_hunter" / "strategy_changelog.md").read_text(encoding="utf-8")
    strategy = (tmp_path / "gold_hunter" / "strategy.md").read_text(encoding="utf-8")
    assert "min_alerts_per_24h" in strategy
    assert "snapshot_gold_alerts_count=0" in strategy
    assert "continuation gate" in strategy

    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=2_200,
    )
    assert len(jsonl(tmp_path / "gold_hunter" / "candidates_seen.jsonl")) == 1
    assert conn.execute("SELECT COUNT(*) FROM candidates_seen").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM achievers_seen").fetchone()[0] == 2
    assert json.loads((tmp_path / "gold_hunter" / "state.json").read_text(encoding="utf-8"))["tick_count"] == 1
    assert (
        (tmp_path / "gold_hunter" / "strategy_changelog.md")
        .read_text(encoding="utf-8")
        .count("strategy update")
        == 1
    )

    live_state["last_refresh_at"] = 2_260
    live_state["next_refresh_at"] = 2_320
    export_gold_hunter_state(
        live_state,
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=2_260,
    )
    assert len(jsonl(tmp_path / "gold_hunter" / "candidates_seen.jsonl")) == 2
    assert json.loads((tmp_path / "gold_hunter" / "state.json").read_text(encoding="utf-8"))["tick_count"] == 2



def test_persist_goal_ledgers_to_db_keeps_existing_current_strategy_annotation_when_new_row_is_raw_only(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    DexscreenStore(db_path).db.close()

    annotated_row = {
        "achiever_id": "1h_2x:0xpool:1000",
        "token_address": "0xtoken",
        "pair_address": "0xpool",
        "symbol": "KEEP",
        "reference_ts": 1000,
        "reference_mc": 10_000.0,
        "hit_ts": 1100,
        "hit_path": "1h_2x",
        "peak_mc_1h": 25_000.0,
        "peak_mc_6h": 25_000.0,
        "covered_by_alert_id": "",
        "coverage_status": "FN",
        "data_gap": "",
        "source": "snapshot_scan",
        "strategy_version": "test",
        "current_strategy_status": "still_open",
        "actionable": False,
        "root_cause": "strict_snapshot_late_without_preholder_not_rescued",
    }
    raw_only_row = {
        **annotated_row,
        "current_strategy_status": "raw_only",
        "actionable": True,
        "root_cause": "",
    }

    _persist_goal_ledgers_to_db(db_path, candidate_rows=[], achiever_rows=[annotated_row])
    _persist_goal_ledgers_to_db(db_path, candidate_rows=[], achiever_rows=[raw_only_row])

    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT current_strategy_status, actionable, root_cause, raw_json FROM achievers_seen WHERE achiever_id=?",
        ("1h_2x:0xpool:1000",),
    ).fetchone()
    conn.close()

    assert row is not None
    assert row[0] == "still_open"
    assert row[1] == 0
    assert row[2] == "strict_snapshot_late_without_preholder_not_rescued"
    raw = json.loads(row[3])
    assert raw["current_strategy_status"] == "still_open"
    assert raw["actionable"] is False
    assert raw["root_cause"] == "strict_snapshot_late_without_preholder_not_rescued"
