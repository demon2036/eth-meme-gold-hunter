from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def load_search_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_ignition_underconfirmed_rule_search.py"
    spec = importlib.util.spec_from_file_location("update_ignition_underconfirmed_rule_search", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def test_search_ignition_underconfirmed_candidate_rules_ranks_by_rescue_then_extra_noise(tmp_path) -> None:
    search = load_search_module()
    fn_review_path = tmp_path / "fn_review.jsonl"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    _write_jsonl(
        fn_review_path,
        [
            {
                "fn_id": "pos-1",
                "symbol": "A",
                "token_address": "0x1111111111111111111111111111111111111111",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
            {
                "fn_id": "pos-2",
                "symbol": "B",
                "token_address": "0x2222222222222222222222222222222222222222",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
            {
                "fn_id": "pre-1",
                "symbol": "C",
                "token_address": "0x3333333333333333333333333333333333333333",
                "best_possible_alert_ts": 1_200,
                "actionable": True,
                "root_cause": "other_watch_reject",
            },
        ],
    )

    _write_jsonl(
        candidates_path,
        [
            {
                "symbol": "A",
                "token_address": "0x1111111111111111111111111111111111111111",
                "seen_ts": 1_100,
                "decision": "WATCH",
                "no_alert_reason": "dex_ignition",
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 200,
                    "market_cap_usd": 60_000,
                    "liquidity_usd": 20_000,
                    "m5_change_pct": 45.0,
                    "h1_change_pct": 65.0,
                    "h6_change_pct": 65.0,
                    "m5_buys": 6,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                },
            },
            {
                "symbol": "B",
                "token_address": "0x2222222222222222222222222222222222222222",
                "seen_ts": 1_100,
                "decision": "WATCH",
                "no_alert_reason": "dex_ignition",
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 260,
                    "market_cap_usd": 90_000,
                    "liquidity_usd": 21_000,
                    "m5_change_pct": 55.0,
                    "h1_change_pct": 55.0,
                    "h6_change_pct": 55.0,
                    "m5_buys": 5,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                },
            },
            {
                "symbol": "C",
                "token_address": "0x3333333333333333333333333333333333333333",
                "seen_ts": 1_100,
                "decision": "WATCH",
                "no_alert_reason": "dex_ignition",
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 40,
                    "market_cap_usd": 40_000,
                    "liquidity_usd": 15_000,
                    "m5_change_pct": 80.0,
                    "h1_change_pct": 80.0,
                    "h6_change_pct": 80.0,
                    "m5_buys": 7,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                },
            },
            {
                "symbol": "D",
                "token_address": "0x4444444444444444444444444444444444444444",
                "seen_ts": 1_100,
                "decision": "WATCH",
                "no_alert_reason": "dex_ignition",
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 190,
                    "market_cap_usd": 70_000,
                    "liquidity_usd": 18_000,
                    "m5_change_pct": 45.0,
                    "h1_change_pct": 45.0,
                    "h6_change_pct": 45.0,
                    "m5_buys": 5,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                },
            },
            {
                "symbol": "E",
                "token_address": "0x5555555555555555555555555555555555555555",
                "seen_ts": 1_100,
                "decision": "ALERT",
                "no_alert_reason": "formal alert eligible at this tick",
                "raw_context_snapshot": {
                    "primary_source": "ignition",
                    "holder_count": 190,
                    "market_cap_usd": 80_000,
                    "liquidity_usd": 18_000,
                    "m5_change_pct": 52.0,
                    "h1_change_pct": 70.0,
                    "h6_change_pct": 70.0,
                    "m5_buys": 6,
                    "one_minute_diff_pct": 0.0,
                    "report_gate_hits": ["dex_ignition"],
                    "source_tags": ["ignition"],
                    "alert_action": "ENTER_100",
                },
            },
        ],
    )

    result = search.search_ignition_underconfirmed_candidate_rules(
        fn_review_path=fn_review_path,
        candidates_path=candidates_path,
        top_n=3,
    )

    assert result["positive_token_count"] == 2
    top = result["rules"][0]
    assert top["rescued_count"] == 2
    assert top["rescued_symbols"] == ["A", "B"]
    assert top["extra_unalerted_token_count"] == 0
    assert top["profile"] == "h1_or_h6_confirmation"
    assert top["min_h1_or_h6_change_pct"] == 50.0
    assert top["matched_token_count"] == 3  # includes alerted token E
