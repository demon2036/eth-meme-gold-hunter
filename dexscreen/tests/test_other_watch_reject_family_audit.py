from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def load_audit_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_other_watch_reject_family_audit.py"
    spec = importlib.util.spec_from_file_location("update_other_watch_reject_family_audit", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def test_build_other_watch_reject_family_audit_classifies_main_subfamilies(tmp_path) -> None:
    audit = load_audit_module()
    fn_review_path = tmp_path / "fn_review.jsonl"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    _write_jsonl(
        fn_review_path,
        [
            {
                "fn_id": "ignition-1",
                "symbol": "DOT",
                "token_address": "0x1111111111111111111111111111111111111111",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
            {
                "fn_id": "preholder-1",
                "symbol": "ANGEL",
                "token_address": "0x2222222222222222222222222222222222222222",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
            {
                "fn_id": "blind-1",
                "symbol": "SIGMA",
                "token_address": "0x3333333333333333333333333333333333333333",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
            {
                "fn_id": "ignored-1",
                "symbol": "LATE",
                "token_address": "0x4444444444444444444444444444444444444444",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "late_without_preholder_not_rescued",
            },
        ],
    )

    _write_jsonl(
        candidates_path,
        [
            {
                "symbol": "DOT",
                "token_address": "0x1111111111111111111111111111111111111111",
                "seen_ts": 1_100,
                "no_alert_reason": "dex_ignition",
                "holder_count": 240,
                "market_cap_usd": 33_000,
                "m5_change_pct": 25.0,
                "h1_change_pct": 44.0,
                "h6_change_pct": 44.0,
                "m5_buys": 4,
                "one_minute_diff_pct": 0.0,
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 240,
                    "market_cap_usd": 33_000,
                    "m5_change_pct": 25.0,
                    "h1_change_pct": 44.0,
                    "h6_change_pct": 44.0,
                    "m5_buys": 4,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                },
            },
            {
                "symbol": "ANGEL",
                "token_address": "0x2222222222222222222222222222222222222222",
                "seen_ts": 1_100,
                "no_alert_reason": "no formal ENTER gate hit",
                "holder_count": 18,
                "market_cap_usd": 5_500,
                "m5_change_pct": 82.0,
                "h1_change_pct": 92.0,
                "h6_change_pct": 92.0,
                "m5_buys": 7,
                "one_minute_diff_pct": 0.0,
                "raw_context_snapshot": {
                    "primary_source": "board_rank",
                    "holder_count": 18,
                    "market_cap_usd": 5_500,
                    "m5_change_pct": 82.0,
                    "h1_change_pct": 92.0,
                    "h6_change_pct": 92.0,
                    "m5_buys": 7,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_rank_m5", "dex_rank_h1"],
                    "source_tags": ["board_rank"],
                },
            },
            {
                "symbol": "SIGMA",
                "token_address": "0x3333333333333333333333333333333333333333",
                "seen_ts": 1_100,
                "no_alert_reason": "no formal ENTER gate hit",
                "holder_count": 640,
                "market_cap_usd": 72_000,
                "m5_change_pct": 0.0,
                "h1_change_pct": 0.0,
                "h6_change_pct": 0.0,
                "m5_buys": 1,
                "one_minute_diff_pct": 0.0,
                "raw_context_snapshot": {
                    "primary_source": "movers",
                    "holder_count": 640,
                    "market_cap_usd": 72_000,
                    "m5_change_pct": 0.0,
                    "h1_change_pct": 0.0,
                    "h6_change_pct": 0.0,
                    "m5_buys": 1,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": [],
                    "source_tags": ["movers"],
                },
            },
        ],
    )

    result = audit.build_other_watch_reject_family_audit(
        fn_review_path=fn_review_path,
        candidates_path=candidates_path,
    )

    assert result["family_count"] == 3
    assert result["subfamily_counts"] == {
        "ignition_seen_holder_ready_but_underconfirmed": 1,
        "pre_holder_not_ready_before_best_window": 1,
        "source_context_blind_spot": 1,
    }

    rows_by_symbol = {row["symbol"]: row for row in result["rows"]}
    assert rows_by_symbol["DOT"]["subfamily"] == "ignition_seen_holder_ready_but_underconfirmed"
    assert rows_by_symbol["DOT"]["first_source"] == "ignition"
    assert rows_by_symbol["ANGEL"]["subfamily"] == "pre_holder_not_ready_before_best_window"
    assert rows_by_symbol["ANGEL"]["first_holder_count"] == 18
    assert rows_by_symbol["SIGMA"]["subfamily"] == "source_context_blind_spot"
    assert rows_by_symbol["SIGMA"]["decisive_gate_hits"] == []
