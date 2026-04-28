from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

from dexscreen.store import DexscreenStore


def load_backfill_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_fn_review_current_strategy_backfill.py"
    spec = importlib.util.spec_from_file_location("update_fn_review_current_strategy_backfill", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def test_backfill_fn_review_and_achievers_with_current_strategy_status(tmp_path) -> None:
    backfill = load_backfill_module()
    gold_dir = tmp_path / "gold_hunter"
    gold_dir.mkdir()
    source_db = tmp_path / "source.db"
    DexscreenStore(source_db).db.close()
    candidates_path = gold_dir / "candidates_seen.jsonl"
    fn_review_path = gold_dir / "fn_review.jsonl"
    achievers_path = gold_dir / "achievers_seen.jsonl"

    rescued_token = "0x70858e9cc713b353a2e6065dcb886f97015203a5"
    rescued_pair = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    open_token = "0x33333333333333333333333333333333333333bb"
    open_pair = "0x44444444444444444444444444444444444444bb"

    _write_jsonl(
        candidates_path,
        [
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "RESCUED",
                "token_address": rescued_token,
                "token_name": "Rescued",
                "pair_address": rescued_pair,
                "seen_ts": 1_100,
                "seen_utc": _iso(1_100),
                "price_usd": 0.00008,
                "market_cap_usd": 80_000.0,
                "liquidity_usd": 20_000.0,
                "m5_change_pct": 12.0,
                "h1_change_pct": 140.0,
                "h6_change_pct": 140.0,
                "m5_buys": 9,
                "one_minute_diff_pct": 0.0,
                "holder_count": 160,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank"],
                    "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": rescued_token,
                            "pair": rescued_pair,
                            "symbol": "RESCUED",
                            "name": "Rescued",
                            "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
                            "price_usd": 0.00008,
                            "market_cap_usd": 80_000.0,
                            "fdv_usd": 80_000.0,
                            "liquidity_usd": 20_000.0,
                            "volume_m5_usd": 500.0,
                            "volume_h1_usd": 2_500.0,
                            "m5_change_pct": 12.0,
                            "h1_change_pct": 140.0,
                            "h6_change_pct": 140.0,
                            "m5_buys": 9,
                            "m5_sells": 1,
                            "one_minute_diff_pct": 0.0,
                            "holder_count": 160,
                            "board_rank": 12,
                            "timeframe": "h1",
                            "report_gate_source": "dex_rank_h1",
                            "report_gate": {
                                "source": "dex_rank_h1",
                                "rank_by": "h1",
                                "board_rank": 12,
                                "price_change_pct": 140.0,
                            },
                            "report_gate_hits": ["dex_rank_h1"],
                            "kols": 2,
                            "kol_hold_count": 1,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "OPEN",
                "token_address": open_token,
                "token_name": "Open",
                "pair_address": open_pair,
                "seen_ts": 1_000,
                "seen_utc": _iso(1_000),
                "price_usd": 1.0,
                "market_cap_usd": 260_000.0,
                "liquidity_usd": 12_000.0,
                "m5_change_pct": 5.0,
                "h1_change_pct": 40.0,
                "h6_change_pct": 200.0,
                "m5_buys": 2,
                "one_minute_diff_pct": 0.0,
                "holder_count": 170,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank"],
                    "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": open_token,
                            "pair": open_pair,
                            "symbol": "OPEN",
                            "name": "Open",
                            "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
                            "price_usd": 1.0,
                            "market_cap_usd": 260_000.0,
                            "fdv_usd": 260_000.0,
                            "liquidity_usd": 12_000.0,
                            "volume_m5_usd": 100.0,
                            "volume_h1_usd": 500.0,
                            "m5_change_pct": 5.0,
                            "h1_change_pct": 40.0,
                            "h6_change_pct": 200.0,
                            "m5_buys": 2,
                            "m5_sells": 1,
                            "one_minute_diff_pct": 0.0,
                            "holder_count": 170,
                            "board_rank": 15,
                            "timeframe": "h6",
                            "report_gate_source": "dex_rank_h6",
                            "report_gate": {
                                "source": "dex_rank_h6",
                                "rank_by": "h6",
                                "board_rank": 15,
                                "price_change_pct": 200.0,
                            },
                            "report_gate_hits": ["dex_rank_h6"],
                            "kols": 0,
                            "kol_hold_count": 0,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
        ],
    )

    _write_jsonl(
        fn_review_path,
        [
            {
                "fn_id": f"{rescued_token}:1200:1h_2x_or_6h_6x",
                "token_address": rescued_token,
                "pair_address": rescued_pair,
                "symbol": "RESCUED",
                "best_possible_alert_ts": 1_200,
                "best_possible_alert_utc": _iso(1_200),
                "MC_at_possible_alert": 80_000.0,
                "future_peak_mc": 180_000.0,
                "would_have_hit": "1h_2x_or_6h_6x",
                "features_then": {
                    "pair_address": rescued_pair,
                    "first_snapshot_ts": 1_100,
                    "first_snapshot_utc": _iso(1_100),
                    "first_snapshot_market_cap_usd": 80_000.0,
                    "first_100k_ts": 1_100,
                    "first_100k_utc": _iso(1_100),
                    "first_100k_market_cap_usd": 80_000.0,
                    "first_100pct_ts": 1_100,
                    "first_100pct_utc": _iso(1_100),
                    "first_100pct_market_cap_usd": 80_000.0,
                    "reference_market_cap_usd": 180_000.0,
                    "peak_market_cap_usd": 180_000.0,
                },
            },
            {
                "fn_id": f"{open_token}:1000:1h_2x_or_6h_6x",
                "token_address": open_token,
                "pair_address": open_pair,
                "symbol": "OPEN",
                "best_possible_alert_ts": 1_000,
                "best_possible_alert_utc": _iso(1_000),
                "MC_at_possible_alert": 260_000.0,
                "future_peak_mc": 600_000.0,
                "would_have_hit": "1h_2x_or_6h_6x",
                "features_then": {
                    "pair_address": open_pair,
                    "first_snapshot_ts": 1_000,
                    "first_snapshot_utc": _iso(1_000),
                    "first_snapshot_market_cap_usd": 260_000.0,
                    "first_100k_ts": 1_000,
                    "first_100k_utc": _iso(1_000),
                    "first_100k_market_cap_usd": 260_000.0,
                    "first_100pct_ts": 1_000,
                    "first_100pct_utc": _iso(1_000),
                    "first_100pct_market_cap_usd": 260_000.0,
                    "reference_market_cap_usd": 600_000.0,
                    "peak_market_cap_usd": 600_000.0,
                },
            },
        ],
    )

    _write_jsonl(
        achievers_path,
        [
            {
                "achiever_id": f"1h_2x:{rescued_pair}:1200",
                "token_address": rescued_token,
                "pair_address": rescued_pair,
                "symbol": "RESCUED",
                "reference_ts": 1_200,
                "reference_mc": 80_000.0,
                "hit_ts": 1_200,
                "hit_path": "1h_2x",
                "peak_mc_1h": 180_000.0,
                "peak_mc_6h": 0.0,
                "covered_by_alert_id": "",
                "coverage_status": "FN",
                "source": "live_gainer_recall_miss",
            },
            {
                "achiever_id": f"1h_2x:{open_pair}:1000",
                "token_address": open_token,
                "pair_address": open_pair,
                "symbol": "OPEN",
                "reference_ts": 1_000,
                "reference_mc": 260_000.0,
                "hit_ts": 1_000,
                "hit_path": "1h_2x",
                "peak_mc_1h": 600_000.0,
                "peak_mc_6h": 0.0,
                "covered_by_alert_id": "",
                "coverage_status": "FN",
                "source": "live_gainer_recall_miss",
            },
        ],
    )

    result = backfill.backfill_current_strategy_status(
        fn_review_path=fn_review_path,
        achievers_seen_path=achievers_path,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )

    assert result["fn_rows_total"] == 2
    assert result["fn_rows_updated"] == 2
    assert result["achiever_rows_updated"] == 2

    fn_rows = [json.loads(line) for line in fn_review_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rescued = next(row for row in fn_rows if row["symbol"] == "RESCUED")
    still_open = next(row for row in fn_rows if row["symbol"] == "OPEN")
    assert rescued["current_strategy_status"] == "rescued"
    assert rescued["actionable"] is False
    assert rescued["root_cause"] == "current_strategy_rescued"
    assert rescued["rescue_alert_detector"] == "ENTER_100"
    assert "already rescued by the current strategy" in rescued["strategy_fix"]
    assert still_open["current_strategy_status"] == "still_open"
    assert still_open["actionable"] is False
    assert still_open["root_cause"] == "unactionable_source_late_above_continuation_range"
    assert "improve source timing/coverage instead of widening ENTER gates" in still_open["strategy_fix"]

    achievers = [json.loads(line) for line in achievers_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rescued_achiever = next(row for row in achievers if row["symbol"] == "RESCUED")
    open_achiever = next(row for row in achievers if row["symbol"] == "OPEN")
    assert rescued_achiever["current_strategy_status"] == "rescued"
    assert open_achiever["current_strategy_status"] == "still_open"
    assert open_achiever["root_cause"] == "unactionable_source_late_above_continuation_range"


def test_backfill_loads_candidate_histories_once_for_multiple_fn_rows(tmp_path, monkeypatch) -> None:
    backfill = load_backfill_module()
    gold_dir = tmp_path / "gold_hunter"
    gold_dir.mkdir()
    source_db = tmp_path / "source.db"
    DexscreenStore(source_db).db.close()
    candidates_path = gold_dir / "candidates_seen.jsonl"
    fn_review_path = gold_dir / "fn_review.jsonl"
    achievers_path = gold_dir / "achievers_seen.jsonl"

    token_a = "0x1111111111111111111111111111111111111111"
    token_b = "0x2222222222222222222222222222222222222222"
    pair_a = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pair_b = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    _write_jsonl(candidates_path, [])
    _write_jsonl(
        fn_review_path,
        [
            {
                "fn_id": f"{token_a}:1000:1h_2x",
                "token_address": token_a,
                "pair_address": pair_a,
                "symbol": "A",
                "best_possible_alert_ts": 1_000,
                "best_possible_alert_utc": _iso(1_000),
                "MC_at_possible_alert": 10_000.0,
                "future_peak_mc": 50_000.0,
                "features_then": {"pair_address": pair_a},
            },
            {
                "fn_id": f"{token_b}:1100:1h_2x",
                "token_address": token_b,
                "pair_address": pair_b,
                "symbol": "B",
                "best_possible_alert_ts": 1_100,
                "best_possible_alert_utc": _iso(1_100),
                "MC_at_possible_alert": 11_000.0,
                "future_peak_mc": 60_000.0,
                "features_then": {"pair_address": pair_b},
            },
        ],
    )
    _write_jsonl(achievers_path, [])

    load_calls: list[list[str]] = []

    def fake_load_candidate_histories(*, candidates_path, strict_records):
        load_calls.append([str(row["token_address"]) for row in strict_records])
        return {
            token_a: [{"token_address": token_a, "seen_ts": 900}],
            token_b: [{"token_address": token_b, "seen_ts": 1_000}],
        }

    def fake_replay(miss_payload, *, history_rows, source_db_path, current_ts):
        assert history_rows
        return {
            "rescued": True,
            "bucket": "other_watch_reject",
            "first_reason": "dex_ignition",
            "rescue_alert_detector": "ENTER_100",
            "rescue_alert_market_cap_usd": 12_345.0,
        }

    monkeypatch.setattr(backfill.replay_audit, "load_candidate_histories", fake_load_candidate_histories)
    monkeypatch.setattr(backfill.live_monitor, "_replay_live_gainer_recall_miss_counterfactual", fake_replay)

    backfill.backfill_current_strategy_status(
        fn_review_path=fn_review_path,
        achievers_seen_path=achievers_path,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )

    assert load_calls == [[token_a, token_b]]


def test_annotate_fn_row_current_strategy_filters_preloaded_histories_to_hit_ts(tmp_path, monkeypatch) -> None:
    backfill = load_backfill_module()
    source_db = tmp_path / "source.db"
    DexscreenStore(source_db).db.close()

    token = "0x3333333333333333333333333333333333333333"
    pair = "0xcccccccccccccccccccccccccccccccccccccccc"
    observed_seen_ts: list[int] = []

    def fake_replay(miss_payload, *, history_rows, source_db_path, current_ts):
        observed_seen_ts[:] = [int(row["seen_ts"]) for row in history_rows]
        return {
            "rescued": True,
            "bucket": "other_watch_reject",
            "first_reason": "dex_ignition",
            "rescue_alert_detector": "ENTER_100",
            "rescue_alert_market_cap_usd": 54_321.0,
        }

    monkeypatch.setattr(backfill.live_monitor, "_replay_live_gainer_recall_miss_counterfactual", fake_replay)

    annotated = backfill.annotate_fn_row_current_strategy(
        {
            "fn_id": f"{token}:1000:1h_2x",
            "token_address": token,
            "pair_address": pair,
            "symbol": "FILTER",
            "best_possible_alert_ts": 1_000,
            "best_possible_alert_utc": _iso(1_000),
            "MC_at_possible_alert": 10_000.0,
            "future_peak_mc": 50_000.0,
            "features_then": {"pair_address": pair},
        },
        candidates_path=tmp_path / "unused.jsonl",
        source_db_path=source_db,
        preloaded_histories={
            token: [
                {"token_address": token, "seen_ts": 900},
                {"token_address": token, "seen_ts": 1_050},
            ]
        },
    )

    assert annotated["current_strategy_status"] == "rescued"
    assert observed_seen_ts == [900]
