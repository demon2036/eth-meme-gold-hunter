from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_enrich_board_with_alert_outcomes_records_shadow_forward_audit_without_formal_alert(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpair-shadow",
        "token_address": IGNITION_TOKEN,
        "symbol": "SHADOW",
        "token_name": "Shadow",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 15000.0,
        "volume_m5_usd": 5000.0,
        "volume_h1_usd": 20000.0,
        "price_change_m5_pct": 120.0,
        "price_change_h1_pct": 180.0,
        "tx_buys_m5": 8,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    rows = [
        {
            "token_address": IGNITION_TOKEN,
            "pair_address": "0xpair-shadow",
            "symbol": "SHADOW",
            "report_eligible": True,
            "alert_eligible": False,
            "report_gate_source": "dex_ignition",
            "report_gate_hits": ["dex_ignition"],
            "source_tags": ["ignition"],
            "latest_event_ts_ms": 1_000_000,
            "market_cap_usd": 100000.0,
            "liquidity_usd": 15000.0,
            "m5_change_pct": 120.0,
            "m5_buys": 8,
            "forward_audit_action": "SHADOW_M5_120",
            "forward_audit_reason": "strong_m5_not_enter_100",
            "holder_count": 101,
        }
    ]

    enrich_board_with_alert_outcomes(rows, store=store, current_ts=5000)
    store.insert_snapshot(ts=5300, market_cap_usd=250000.0, **common)

    formal = store.summarize_alert_outcomes(current_ts=9000)
    forward = store.summarize_forward_audits(current_ts=9000)
    assert formal["total_alerts"] == 0
    assert forward["by_action"]["SHADOW_M5_120"]["total_alerts"] == 1
    assert forward["by_action"]["SHADOW_M5_120"]["gold_dog_hit_alerts"] == 1

def test_live_monitor_snapshot_includes_backtest_comparison(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    config_path = tmp_path / "config.json"
    db_path = tmp_path / "dexscreen.db"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(db_path),
                "jsonl_path": str(tmp_path / "alerts.jsonl"),
                "movers_output_path": str(tmp_path / "movers.json"),
                "scan_interval_sec": 60,
                "host": "127.0.0.1",
                "port": 18081,
            }
        ),
        encoding="utf-8",
    )
    backtest_path = tmp_path / "report_run_backtest.json"
    backtest_path.write_text(
        json.dumps(
            {
                "ignition_gate_comparison": {
                    "legacy": {"hit_rate_pct": 14.55, "completed": 220, "hits": 32, "total": 266},
                    "precision": {"hit_rate_pct": 27.91, "completed": 43, "hits": 12, "total": 53},
                    "precision_vs_legacy": {"hit_rate_pct_delta": 13.36, "candidate_reduction_pct": 80.08},
                },
                "precision_capture_gate_comparison": {
                    "capture": {"hit_rate_pct": 100.0, "completed": 3, "hits": 3, "total": 3},
                    "precision_plus_capture": {"hit_rate_pct": 92.31, "completed": 13, "hits": 12, "total": 14},
                    "capture_vs_precision": {"added_completed": 3, "added_hits": 3, "added_misses": 0, "added_hit_rate_pct": 100.0, "combined_hit_rate_pct_delta": 2.31},
                },
                "runtime_success_coverage_audit": {
                    "total_ignition_successes": 41,
                    "precision_successes": 9,
                    "capture_successes": 3,
                    "fast_mover_successes": 7,
                    "covered_successes": 19,
                    "uncovered_successes": 22,
                    "cover_rate_pct": 46.34,
                    "uncovered_top": [{"symbol": "AIB"}, {"symbol": "MAXXING"}],
                },
                "runtime_uncovered_shadow_candidates_top": [
                    {
                        "feature_labels": ["MC<=15k", "30<=m5<60", "KOL>=6"],
                        "completed": 2,
                        "hits": 2,
                        "misses": 0,
                        "sample_symbols": ["LILCENT", "Foid"],
                        "window_stats": {
                            "older_half": {"completed": 1, "hits": 1, "misses": 0, "hit_rate_pct": 100.0},
                            "newer_half": {"completed": 1, "hits": 1, "misses": 0, "hit_rate_pct": 100.0},
                            "recent_20": {"completed": 2, "hits": 2, "misses": 0, "hit_rate_pct": 100.0},
                        },
                    }
                ],
                "recommended_runtime_uncovered_shadow_candidate": {},
                "recommended_ignition_profile": {"m5_min": 30.0, "mc_max": 20000.0, "kols_min": 0},
                "precision_profile_sweep_top": [{"mc_max": 12000.0, "m5_min": 30.0, "hit_rate_pct": 47.37}],
                "recommended_precision_profile": {"mc_max": 15000.0, "m5_min": 45.0, "m5_buys_min": 2, "kols_min": 0, "one_minute_diff_min": 0.0},
                "recommended_precision_next_step": {"mc_max": 14000.0, "m5_min": 60.0, "m5_buys_min": 2, "kols_min": 0, "one_minute_diff_min": 0.0, "completed": 18, "hit_rate_pct": 44.44},
                "recommended_precision_runtime_next_step": {"mc_max": 12000.0, "m5_min": 90.0, "m5_buys_min": 2, "kols_min": 0, "one_minute_diff_min": 30.0, "gate_logic": "m5_or_one_minute_diff", "completed": 8, "hit_rate_pct": 62.5},
                "precision_momentum_overlay_top": [{"one_minute_diff_min": 20.0, "m5_min": 30.0, "hit_rate_pct": 75.0, "completed": 4}],
                "recommended_precision_momentum_overlay": {"one_minute_diff_min": 20.0, "m5_min": 30.0, "hit_rate_pct": 75.0, "completed": 4},
                "precision_runtime_expansion_top": [{"branch_key": "promo_m5_20", "hit_rate_pct": 90.0, "completed": 10, "added_hits": 1, "window_stats": {"recent_20": {"completed": 5, "hits": 5, "added_hits": 0}}}],
                "recommended_precision_runtime_expansion": {"branch_key": "promo_m5_20", "hit_rate_pct": 90.0, "completed": 10, "added_hits": 1, "window_stats": {"recent_20": {"completed": 5, "hits": 5, "added_hits": 0}}},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(lm, "DEFAULT_BACKTEST_OUTPUT_PATH", backtest_path)

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )

    payload = monitor.snapshot()

    assert payload["backtests"]["ignition_gate_comparison"]["precision"]["hit_rate_pct"] == 27.91
    assert payload["backtests"]["precision_capture_gate_comparison"]["capture"]["hit_rate_pct"] == 100.0
    assert payload["backtests"]["precision_capture_gate_comparison"]["capture_vs_precision"]["added_hits"] == 3
    assert payload["backtests"]["runtime_success_coverage_audit"]["cover_rate_pct"] == 46.34
    assert payload["backtests"]["runtime_success_coverage_audit"]["uncovered_top"][0]["symbol"] == "AIB"
    assert payload["backtests"]["runtime_uncovered_shadow_candidates_top"][0]["hits"] == 2
    assert payload["backtests"]["runtime_uncovered_shadow_candidates_top"][0]["window_stats"]["recent_20"]["hits"] == 2
    assert payload["backtests"]["recommended_runtime_uncovered_shadow_candidate"] == {}
    assert payload["backtests"]["ignition_gate_comparison"]["precision_vs_legacy"]["candidate_reduction_pct"] == 80.08
    assert payload["backtests"]["recommended_ignition_profile"]["m5_min"] == 30.0
    assert payload["backtests"]["recommended_precision_profile"]["mc_max"] == 15000.0
    assert payload["backtests"]["recommended_precision_profile"]["m5_min"] == 45.0
    assert payload["backtests"]["recommended_precision_next_step"]["mc_max"] == 14000.0
    assert payload["backtests"]["recommended_precision_runtime_next_step"]["gate_logic"] == "m5_or_one_minute_diff"
    assert payload["backtests"]["precision_profile_sweep_top"][0]["hit_rate_pct"] == 47.37
    assert payload["backtests"]["recommended_precision_momentum_overlay"]["one_minute_diff_min"] == 20.0
    assert payload["backtests"]["precision_runtime_expansion_top"][0]["branch_key"] == "promo_m5_20"
    assert payload["backtests"]["recommended_precision_runtime_expansion"]["added_hits"] == 1
    assert payload["backtests"]["recommended_precision_runtime_expansion"]["window_stats"]["recent_20"]["added_hits"] == 0
    assert payload["backtests"]["runtime_precision_ignition_gate"]["market_cap_usd_max"] == 12000.0
    assert payload["backtests"]["runtime_precision_ignition_gate"]["m5_change_pct_min"] == 150.0
    assert payload["backtests"]["runtime_precision_ignition_gate"]["one_minute_diff_pct_min"] == 30.0
    assert payload["backtests"]["runtime_precision_capture_gate"]["market_cap_usd_max"] == 11000.0
    assert payload["backtests"]["runtime_precision_capture_gate"]["m5_change_pct_max_exclusive"] == 30.0

def test_live_monitor_snapshot_includes_outcome_summary(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")

    config_path = tmp_path / "config.json"
    db_path = tmp_path / "dexscreen.db"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(db_path),
                "jsonl_path": str(tmp_path / "alerts.jsonl"),
                "movers_output_path": str(tmp_path / "movers.json"),
            }
        ),
        encoding="utf-8",
    )

    store = DexscreenStore(db_path)
    common = {
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 15_000.0,
        "liquidity_usd": 10_000.0,
        "volume_m5_usd": 2_000.0,
        "volume_h1_usd": 5_000.0,
        "price_change_m5_pct": 20.0,
        "price_change_h1_pct": 30.0,
        "tx_buys_m5": 3,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100_000.0,
        "raw": {},
    }
    store.record_alert(
        detector="dex_mover_1m",
        pool_address="0xpool-hit",
        token_address="0xtoken-hit",
        trigger_ts=1000,
        market_cap_usd=15_000.0,
        payload={"symbol": "HIT", "kols": 5},
    )
    store.insert_snapshot(pool_address="0xpool-hit", ts=1000, market_cap_usd=15_000.0, **common)
    store.insert_snapshot(pool_address="0xpool-hit", ts=1300, market_cap_usd=31_000.0, **common)
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken-shadow",
        trigger_ts=1000,
        market_cap_usd=15_000.0,
        payload={"symbol": "SHADOW", "holder_count": 101},
    )
    store.insert_snapshot(pool_address="0xpool-shadow", ts=1000, market_cap_usd=15_000.0, **common)
    store.insert_snapshot(pool_address="0xpool-shadow", ts=1300, market_cap_usd=131_000.0, **common)

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )

    payload = monitor.snapshot()

    assert payload["outcomes"]["total_alerts"] == 1
    assert payload["outcomes"]["completed_alerts"] == 1
    assert payload["outcomes"]["hit_alerts"] == 1
    assert payload["outcomes"]["hit_rate_pct"] == 100.0
    assert payload["outcomes"]["by_detector"]["dex_mover_1m"]["hit_alerts"] == 1
    assert payload["outcomes"]["threshold_suggestions"]["one_minute_diff_pct_min"]["value"] == 20.0
    assert payload["strict_outcomes"]["total_alerts"] == 0
    assert payload["strict_outcomes"]["completed_alerts"] == 0
    assert payload["strict_outcomes"]["accuracy_status"] == "insufficient_data"
    assert payload["forward_audits"]["by_action"]["SHADOW_M5_120"]["gold_dog_hit_alerts"] == 1


def test_live_monitor_snapshot_includes_adjudication_queue_and_summary(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")

    config_path = tmp_path / "config.json"
    db_path = tmp_path / "dexscreen.db"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(db_path),
                "jsonl_path": str(tmp_path / "alerts.jsonl"),
                "movers_output_path": str(tmp_path / "movers.json"),
            }
        ),
        encoding="utf-8",
    )

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.adjudication_states = {
        "0xqueued": lm.AdjudicationState(token_address="0xqueued", candidate_class="promotable_near_miss", status="queued"),
        "0xrunning": lm.AdjudicationState(token_address="0xrunning", candidate_class="boundary_formal", status="running"),
        "0xdone": lm.AdjudicationState(
            token_address="0xdone",
            candidate_class="promotable_near_miss",
            status="done",
            decision="PROMOTE_TO_FORMAL",
            adjudicator_result="fast_prefetch_promote",
        ),
    }

    payload = monitor.snapshot()

    assert payload["report_queue"]["known"] == payload["queue"]["known"]
    assert payload["adjudication_queue"]["queued"] == 1
    assert payload["adjudication_queue"]["running"] == 1
    assert payload["adjudication_queue"]["done"] == 1
    assert payload["adjudication_summary"]["by_candidate_class"]["promotable_near_miss"] == 2
    assert payload["adjudication_summary"]["by_status"]["done"] == 1
    assert payload["adjudication_summary"]["by_decision"]["PROMOTE_TO_FORMAL"] == 1
    assert payload["adjudication_summary"]["by_adjudicator_result"]["fast_prefetch_promote"] == 1


def test_live_monitor_snapshot_splits_raw_recall_misses_by_current_strategy_counterfactual(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")

    config_path = tmp_path / "config.json"
    db_path = tmp_path / "dexscreen.db"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(db_path),
                "jsonl_path": str(tmp_path / "alerts.jsonl"),
                "movers_output_path": str(tmp_path / "movers.json"),
            }
        ),
        encoding="utf-8",
    )

    store = DexscreenStore(db_path)
    rescued_token = "0x11111111111111111111111111111111111111aa"
    rescued_pool = "0x22222222222222222222222222222222222222aa"
    open_token = "0x33333333333333333333333333333333333333bb"
    open_pool = "0x44444444444444444444444444444444444444bb"

    _insert_recall_snapshot(store, pool=rescued_pool, token=rescued_token, ts=1_000, market_cap=7_000.0, h6_change=80.0, holder_count=90)
    _insert_recall_snapshot(store, pool=rescued_pool, token=rescued_token, ts=1_200, market_cap=210_000.0, h6_change=600.0, holder_count=180)
    _insert_recall_snapshot(store, pool=open_pool, token=open_token, ts=1_000, market_cap=260_000.0, h6_change=200.0, holder_count=170)

    gold_dir = output_root / "gold_hunter"
    gold_dir.mkdir(parents=True)
    (gold_dir / "state.json").write_text(
        json.dumps({"last_tick_ts": 1_200, "strategy_version": "test_strategy", "source_db_path": str(db_path)}),
        encoding="utf-8",
    )
    (gold_dir / "metrics.json").write_text(json.dumps({"strategy_version": "test_strategy"}), encoding="utf-8")
    candidate_rows = [
        {
            "token_address": rescued_token,
            "pair_address": rescued_pool,
            "symbol": "RESCUE",
            "market_cap_usd": 7_000.0,
            "holder_count": 90,
            "seen_ts": 1_000,
            "seen_utc": "1970-01-01T00:16:40+00:00",
            "raw_context_snapshot": {
                "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
                "source_rows": {
                    "board_rank": {
                        "token": rescued_token,
                        "pair": rescued_pool,
                        "symbol": "RESCUE",
                        "name": "Rescue",
                        "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
                        "report_gate_source": "dex_rank_h1",
                        "timeframe": "h1",
                        "market_cap_usd": 7_000.0,
                        "liquidity_usd": 10_000.0,
                        "m5_change_pct": 20.0,
                        "h1_change_pct": 130.0,
                        "h6_change_pct": 130.0,
                        "one_minute_diff_pct": 0.0,
                        "m5_buys": 2,
                        "holder_count": 90,
                        "price_usd": 1.0,
                    }
                },
            },
        },
        {
            "token_address": rescued_token,
            "pair_address": rescued_pool,
            "symbol": "RESCUE",
            "market_cap_usd": 9_000.0,
            "holder_count": 180,
            "seen_ts": 1_050,
            "seen_utc": "1970-01-01T00:17:30+00:00",
            "raw_context_snapshot": {
                "report_gate_source": "dex_rank_h1",
                "source_rows": {
                    "board_rank": {
                        "token": rescued_token,
                        "pair": rescued_pool,
                        "symbol": "RESCUE",
                        "name": "Rescue",
                        "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
                        "report_gate_source": "dex_rank_h1",
                        "timeframe": "h1",
                        "market_cap_usd": 9_000.0,
                        "liquidity_usd": 10_000.0,
                        "m5_change_pct": 70.0,
                        "h1_change_pct": 80.0,
                        "h6_change_pct": 80.0,
                        "one_minute_diff_pct": 60.0,
                        "m5_buys": 10,
                        "holder_count": 180,
                        "price_usd": 1.0,
                    }
                },
            },
        },
        {
            "token_address": open_token,
            "pair_address": open_pool,
            "symbol": "OPEN",
            "market_cap_usd": 260_000.0,
            "holder_count": 170,
            "seen_ts": 1_000,
            "seen_utc": "1970-01-01T00:16:40+00:00",
            "raw_context_snapshot": {
                "report_gate_source": "LATE_GOLD_WATCH",
                "source_rows": {
                    "board_rank": {
                        "token": open_token,
                        "pair": open_pool,
                        "symbol": "OPEN",
                        "name": "Open",
                        "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
                        "report_gate_source": "dex_rank_h6",
                        "timeframe": "h6",
                        "market_cap_usd": 260_000.0,
                        "liquidity_usd": 12_000.0,
                        "m5_change_pct": 5.0,
                        "h1_change_pct": 40.0,
                        "h6_change_pct": 200.0,
                        "one_minute_diff_pct": 0.0,
                        "m5_buys": 2,
                        "holder_count": 170,
                        "price_usd": 1.0,
                    }
                },
            },
        },
    ]
    (gold_dir / "candidates_seen.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in candidate_rows),
        encoding="utf-8",
    )

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.board = [
        {
            "token_address": rescued_token,
            "pair_address": rescued_pool,
            "symbol": "RESCUE",
            "market_cap_usd": 210_000.0,
            "h6_change_pct": 600.0,
            "holder_count": 180,
            "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
        },
        {
            "token_address": open_token,
            "pair_address": open_pool,
            "symbol": "OPEN",
            "market_cap_usd": 260_000.0,
            "h6_change_pct": 200.0,
            "holder_count": 170,
            "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
        },
    ]

    payload = monitor.snapshot()

    assert payload["live_gainer_recall"]["miss_count"] == 2
    overlay = payload["live_gainer_recall_counterfactual"]
    assert overlay["raw_miss_count"] == 2
    assert overlay["counterfactual_fixed_count"] == 1
    assert overlay["still_open_count"] == 1
    assert overlay["still_open_actionable_count"] == 0
    assert overlay["still_open_unactionable_count"] == 1
    assert overlay["counterfactual_fixed"][0]["token_address"] == rescued_token
    assert overlay["counterfactual_fixed"][0]["bucket"] == "pre_holder_only"
    assert overlay["counterfactual_fixed"][0]["first_reason"] == "PRE_HOLDER_GOLD_WATCH"
    assert overlay["counterfactual_fixed"][0]["rescue_alert_detector"] == "ENTER_100"
    assert overlay["still_open"][0]["token_address"] == open_token
    assert overlay["still_open"][0]["bucket"] == "late_without_preholder"
    assert overlay["still_open"][0]["first_reason"] == "LATE_GOLD_WATCH"
    assert overlay["still_open"][0]["actionable"] is False
    assert overlay["still_open"][0]["root_cause"] == "unactionable_source_late_above_continuation_range"


def test_live_monitor_snapshot_counterfactual_uses_late_forward_audit_rescue_when_history_misses_decisive_row(
    monkeypatch, tmp_path
) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")

    config_path = tmp_path / "config.json"
    db_path = tmp_path / "dexscreen.db"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(db_path),
                "jsonl_path": str(tmp_path / "alerts.jsonl"),
                "movers_output_path": str(tmp_path / "movers.json"),
            }
        ),
        encoding="utf-8",
    )

    store = DexscreenStore(db_path)
    token = "0xa2ed223d3b3cc5d3024803dc4a25681a7f5ea899"
    pool = "0x8a8878048a2bb146826932a2f666c773491a23fd"
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=50_870.0, h6_change=20.0, holder_count=40)
    store.insert_snapshot(
        pool_address=pool,
        ts=1_150,
        token_address=token,
        symbol="AUDA",
        token_name="Auda",
        price_usd=1.0,
        market_cap_usd=76_870.0,
        fdv_usd=76_870.0,
        liquidity_usd=20_069.98,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=84.69,
        price_change_h1_pct=113.0,
        price_change_h6_pct=71.21,
        tx_buys_m5=11,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={},
    )
    _insert_recall_snapshot(store, pool=pool, token=token, ts=1_300, market_cap=144_566.0, h6_change=140.0, holder_count=233)
    store.record_forward_audit(
        action="LATE_GOLD_WATCH",
        pool_address=pool,
        token_address=token,
        trigger_ts=1_151,
        market_cap_usd=76_870.0,
        payload={
            "symbol": "AUDA",
            "reason": "holder_gt_100_change_gte_100pct_without_enter_100",
            "source_tags": ["board_rank", "ignition", "movers"],
            "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1", "LATE_GOLD_WATCH"],
            "one_minute_diff_pct": 0.0,
            "m5_change_pct": 84.69,
            "h1_change_pct": 113.0,
            "h6_change_pct": 71.21,
            "m5_buys": 11,
            "holder_count": 224,
            "enter_100_blockers": [
                "already_reached_100pct_change",
                "market_cap_usd_gt_12000",
                "one_minute_diff_pct_lt_50",
            ],
        },
    )

    gold_dir = output_root / "gold_hunter"
    gold_dir.mkdir(parents=True)
    (gold_dir / "state.json").write_text(
        json.dumps({"last_tick_ts": 1_300, "strategy_version": "test_strategy", "source_db_path": str(db_path)}),
        encoding="utf-8",
    )
    (gold_dir / "metrics.json").write_text(json.dumps({"strategy_version": "test_strategy"}), encoding="utf-8")
    (gold_dir / "candidates_seen.jsonl").write_text(
        json.dumps(
            {
                "token_address": token,
                "pair_address": pool,
                "symbol": "AUDA",
                "market_cap_usd": 105_641.0,
                "holder_count": 226,
                "seen_ts": 1_220,
                "seen_utc": "1970-01-01T00:20:20+00:00",
                "raw_context_snapshot": {
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": token,
                            "pair": pool,
                            "symbol": "AUDA",
                            "name": "Auda",
                            "debot_url": f"https://app.debot.ai/token/eth/{token}",
                            "report_gate_source": "dex_rank_h1",
                            "timeframe": "h1",
                            "market_cap_usd": 105_641.0,
                            "liquidity_usd": 24_954.63,
                            "m5_change_pct": 49.36,
                            "h1_change_pct": 193.0,
                            "h6_change_pct": 135.0,
                            "one_minute_diff_pct": 10.28,
                            "m5_buys": 9,
                            "holder_count": 226,
                            "price_usd": 1.0,
                        }
                    },
                },
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.board = [
        {
            "token_address": token,
            "pair_address": pool,
            "symbol": "AUDA",
            "market_cap_usd": 144_566.0,
            "h6_change_pct": 140.0,
            "holder_count": 233,
            "debot_url": f"https://app.debot.ai/token/eth/{token}",
        }
    ]

    payload = monitor.snapshot()

    assert payload["live_gainer_recall"]["miss_count"] == 1
    overlay = payload["live_gainer_recall_counterfactual"]
    assert overlay["raw_miss_count"] == 1
    assert overlay["counterfactual_fixed_count"] == 1
    assert overlay["still_open_count"] == 0
    assert overlay["still_open_actionable_count"] == 0
    fixed = overlay["counterfactual_fixed"][0]
    assert fixed["token_address"] == token
    assert fixed["bucket"] == "late_without_preholder"
    assert fixed["rescue_alert_detector"] == "ENTER_100"
    assert fixed["rescue_alert_origin"] == "forward_audit_late_seed"
    assert fixed["rescue_alert_trigger_ts"] == 1_151
