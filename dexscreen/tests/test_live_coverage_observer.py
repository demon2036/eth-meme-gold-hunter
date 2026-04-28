import importlib.util
import json
from pathlib import Path


def load_observer_module():
    path = Path(__file__).resolve().parents[1] / "output" / "live_coverage_observer_12h.py"
    spec = importlib.util.spec_from_file_location("live_coverage_observer_12h", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_observer_does_not_mark_late_gold_watch_as_unalerted() -> None:
    observer = load_observer_module()

    row = {
        "symbol": "MAPLE",
        "token_address": "0xd0d7155fbc0be3cf3068b921f5e9e9d5b9480648",
        "holder_count": 107,
        "m5_change_pct": 280.0,
        "alert_action": "LATE_GOLD_WATCH",
        "report_gate_source": "LATE_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "LATE_GOLD_WATCH"],
        "forward_audit_action": "LATE_GOLD_WATCH",
    }

    assert observer.compute_gold_like_unalerted([row]) == []


def test_observer_does_not_mark_pre_holder_watch_as_unalerted_after_holder_cross() -> None:
    observer = load_observer_module()

    row = {
        "symbol": "PREHOLD",
        "token_address": "0xprehold",
        "holder_count": 140,
        "m5_change_pct": 180.0,
        "alert_action": "",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "forward_audit_action": "PRE_HOLDER_GOLD_WATCH",
    }

    assert observer.compute_gold_like_unalerted([row]) == []


def test_observer_treats_empty_api_gold_like_unalerted_as_authoritative() -> None:
    observer = load_observer_module()
    strong_m5_row = {
        "symbol": "MISSME",
        "token_address": "0xmiss",
        "holder_count": 150,
        "m5_change_pct": 180.0,
        "alert_action": "",
        "report_gate_source": "dex_ignition",
        "report_gate_hits": ["dex_ignition"],
    }

    assert observer.select_gold_like_unalerted({"gold_like_unalerted": []}, [strong_m5_row], {}) == []
    assert observer.select_gold_like_unalerted({}, [strong_m5_row], {}) == [strong_m5_row]


def test_observer_finds_holder_gt100_h1_h6_strong_rows_without_formal_alert() -> None:
    observer = load_observer_module()
    miss = {
        "symbol": "SIXH",
        "token_address": "0xsixh",
        "holder_count": 140,
        "m5_change_pct": 12.0,
        "h1_change_pct": 80.0,
        "h6_change_pct": 250.0,
        "alert_action": "",
        "report_gate_source": "dex_rank_h6",
        "report_gate_hits": ["dex_rank_h6"],
    }
    covered = {
        **miss,
        "symbol": "COVERED",
        "token_address": "0xcovered",
        "alert_action": "LATE_GOLD_WATCH",
        "report_gate_source": "LATE_GOLD_WATCH",
        "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
    }
    low_holder = {**miss, "symbol": "LOWHOLD", "token_address": "0xlow", "holder_count": 80}

    rows = observer.compute_holder_gt100_max_ge100_unalerted([miss, covered, low_holder])

    assert rows == [miss]


def test_observer_since_start_recall_excludes_preexisting_first_100() -> None:
    observer = load_observer_module()
    payload = {
        "live_gainer_recall": {
            "metric": "live_gainer_recall",
            "hits": [
                {
                    "status": "hit_prior_low_mc_alert",
                    "symbol": "FIGHT",
                    "token_address": "0xfight",
                    "first_100pct_ts": 1_200,
                }
            ],
            "misses": [
                {
                    "status": "miss_alert_mc_gt_20pct_of_reference",
                    "symbol": "PUNK",
                    "token_address": "0xpunk",
                    "first_100pct_ts": 900,
                },
                {
                    "status": "miss_alert_mc_gt_20pct_of_reference",
                    "symbol": "DDP",
                    "token_address": "0xddp",
                    "first_100pct_ts": 1_300,
                },
            ],
        }
    }

    recall = observer.compact_live_gainer_recall(payload, min_first_100_ts=1_000)

    assert recall["total_candidates"] == 2
    assert recall["hit_count"] == 1
    assert recall["miss_count"] == 1
    assert recall["recall_pct"] == 50.0
    assert [row["symbol"] for row in recall["misses_top"]] == ["DDP"]


def test_observer_since_start_recall_excludes_source_late_high_mc_rows() -> None:
    observer = load_observer_module()
    payload = {
        "live_gainer_recall": {
            "metric": "live_gainer_recall",
            "hits": [],
            "misses": [
                {
                    "status": "miss_alert_mc_gt_20pct_of_reference",
                    "symbol": "OISHII",
                    "token_address": "0xoishii",
                    "first_snapshot_ts": 900,
                    "first_snapshot_market_cap_usd": 168_658.0,
                    "first_100k_ts": 900,
                    "first_100k_market_cap_usd": 168_658.0,
                    "first_100pct_ts": 1_200,
                    "first_100pct_market_cap_usd": 175_382.0,
                },
                {
                    "status": "miss_alert_mc_gt_20pct_of_reference",
                    "symbol": "DDP",
                    "token_address": "0xddp",
                    "first_snapshot_ts": 1_100,
                    "first_snapshot_market_cap_usd": 5_871.0,
                    "first_100k_ts": 1_300,
                    "first_100k_market_cap_usd": 103_446.0,
                    "first_100pct_ts": 1_100,
                    "first_100pct_market_cap_usd": 5_871.0,
                },
            ],
        }
    }

    recall = observer.compact_live_gainer_recall(payload, min_first_100_ts=1_000)

    assert recall["total_candidates"] == 1
    assert recall["miss_count"] == 1
    assert [row["symbol"] for row in recall["misses_top"]] == ["DDP"]


def test_observer_compacts_live_gainer_recall_counterfactual_since_start() -> None:
    observer = load_observer_module()
    payload = {
        "live_gainer_recall_counterfactual": {
            "metric": "live_gainer_recall_counterfactual",
            "counterfactual_fixed": [
                {
                    "symbol": "OLDFIX",
                    "token_address": "0xoldfix",
                    "first_snapshot_ts": 900,
                    "first_snapshot_market_cap_usd": 180_000.0,
                    "first_100k_ts": 900,
                    "first_100k_market_cap_usd": 180_000.0,
                    "first_100pct_ts": 1_100,
                    "bucket": "late_without_preholder",
                    "first_reason": "LATE_GOLD_WATCH",
                    "rescue_alert_detector": "ENTER_100",
                },
                {
                    "symbol": "NEWFIX",
                    "token_address": "0xnewfix",
                    "first_snapshot_ts": 1_100,
                    "first_snapshot_market_cap_usd": 7_000.0,
                    "first_100k_ts": 1_300,
                    "first_100k_market_cap_usd": 180_000.0,
                    "first_100pct_ts": 1_100,
                    "bucket": "pre_holder_then_late",
                    "first_reason": "PRE_HOLDER_GOLD_WATCH",
                    "rescue_alert_detector": "ENTER_100",
                },
            ],
            "still_open": [
                {
                    "symbol": "OLDOPEN",
                    "token_address": "0xoldopen",
                    "first_snapshot_ts": 900,
                    "first_snapshot_market_cap_usd": 260_000.0,
                    "first_100k_ts": 900,
                    "first_100k_market_cap_usd": 260_000.0,
                    "first_100pct_ts": 1_100,
                    "actionable": False,
                    "root_cause": "unactionable_source_late_above_continuation_range",
                },
                {
                    "symbol": "NEWOPEN",
                    "token_address": "0xnewopen",
                    "first_snapshot_ts": 1_100,
                    "first_snapshot_market_cap_usd": 260_000.0,
                    "first_100k_ts": 1_100,
                    "first_100k_market_cap_usd": 260_000.0,
                    "first_100pct_ts": 1_100,
                    "actionable": False,
                    "root_cause": "unactionable_source_late_above_continuation_range",
                },
            ],
        }
    }

    summary = observer.compact_live_gainer_recall_counterfactual(payload, min_first_100_ts=1_000)

    assert summary["counterfactual_fixed_count"] == 1
    assert summary["still_open_count"] == 1
    assert summary["still_open_actionable_count"] == 0
    assert summary["still_open_unactionable_count"] == 1
    assert summary["still_open_by_root_cause"] == {"unactionable_source_late_above_continuation_range": 1}
    assert [row["symbol"] for row in summary["counterfactual_fixed_top"]] == ["NEWFIX"]
    assert [row["symbol"] for row in summary["still_open_top"]] == ["NEWOPEN"]


def test_observer_records_fast_lane_health_fields(monkeypatch) -> None:
    observer = load_observer_module()

    payload = {
        "ok": True,
        "runtime_status": "ok",
        "last_error": "",
        "scan_interval_sec": 40,
        "last_refresh_at": 1_000,
        "next_refresh_at": 1_010,
        "last_source_timings_sec": {
            "promo": 0.0,
            "ignition": 0.0,
            "movers": 0.0,
            "board_rankings": 2.79,
            "merge_enrich": 1.17,
        },
        "board": [],
        "late_gold_watch": [],
        "gold_like_unalerted": [],
        "report_queue": {"known": 2, "queued": 1, "running": 1, "done": 0, "failed": 0, "depth": 2},
        "adjudication_queue": {"known": 5, "queued": 2, "running": 1, "done": 2, "failed": 0, "depth": 3},
        "adjudication_summary": {
            "by_candidate_class": {"promotable_near_miss": 4, "boundary_formal": 1},
            "by_status": {"queued": 2, "running": 1, "done": 2},
            "by_decision": {"PROMOTE_TO_FORMAL": 1, "REJECT": 1},
            "by_adjudicator_result": {"fast_prefetch_promote": 1, "fast_prefetch_no_promote": 1},
        },
        "live_gainer_recall": {"hits": [], "misses": []},
        "live_gainer_recall_counterfactual": {"counterfactual_fixed": [], "still_open": []},
        "strict_outcomes": {},
        "outcomes": {},
        "forward_audits": {},
    }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(observer.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse())

    event = observer.observe_once()

    assert event["ok"] is True
    assert event["runtime_status"] == "ok"
    assert event["next_refresh_delta_sec"] == 10
    assert event["last_source_timings_sec"] == payload["last_source_timings_sec"]
    assert event["report_queue"]["known"] == 2
    assert event["adjudication_queue"]["done"] == 2
    assert event["adjudication_summary"]["by_adjudicator_result"]["fast_prefetch_promote"] == 1
    assert event["board_count"] == 0


def test_observer_runtime_env_overrides_output_and_api_url(monkeypatch, tmp_path) -> None:
    runtime_root = tmp_path / "runtime"
    output_path = tmp_path / "observer.jsonl"
    monkeypatch.setenv("DEXSCREEN_RUNTIME_OUTPUT_ROOT", str(runtime_root))
    monkeypatch.setenv("DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH", str(output_path))
    monkeypatch.setenv("DEXSCREEN_LIVE_API_URL", "http://127.0.0.1:28083/api/live")
    monkeypatch.setenv("DEXSCREEN_OBSERVER_DURATION_SEC", "900")

    observer = load_observer_module()

    assert observer.OUT == output_path.resolve()
    assert observer.URL == "http://127.0.0.1:28083/api/live"
    assert int(observer.END - observer.time.time()) <= 900
