from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_live_monitor_snapshot_exposes_coverage_alerts_for_m5_120_shadow(monkeypatch, tmp_path) -> None:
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
    with monitor.lock:
        monitor.board = [
            {
                "symbol": "WATCHME",
                "token_address": "0xwatch",
                "debot_url": "https://app.debot.ai/token/eth/0xwatch",
                "market_cap_usd": 18_000.0,
                "liquidity_usd": 12_000.0,
                "m5_change_pct": 175.0,
                "h1_change_pct": 220.0,
                "h6_change_pct": 300.0,
                "holder_count": 55,
                "alert_action": "",
                "report_gate_source": "dex_ignition",
                "report_gate_hits": ["dex_ignition"],
                "forward_audit_action": "SHADOW_M5_120",
                "forward_audit_reason": "strong_m5_not_enter_100",
            }
        ]

    payload = monitor.snapshot()

    assert payload["coverage_alerts"] == [
        {
            "action": "SHADOW_M5_120",
            "reason": "strong_m5_not_enter_100",
            "symbol": "WATCHME",
            "token_address": "0xwatch",
            "debot_url": "https://app.debot.ai/token/eth/0xwatch",
            "market_cap_usd": 18_000.0,
            "liquidity_usd": 12_000.0,
            "m5_change_pct": 175.0,
            "h1_change_pct": 220.0,
            "h6_change_pct": 300.0,
            "holder_count": 55,
            "report_gate_source": "dex_ignition",
            "report_gate_hits": ["dex_ignition"],
            "enter_100_blockers": [
                "holder_count_lte_100",
                "already_reached_100pct_change",
                "m5_buys_lt_5",
            ],
        }
    ]

def test_live_monitor_snapshot_exposes_gold_like_unalerted_tripwire(monkeypatch, tmp_path) -> None:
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
    with monitor.lock:
        monitor.board = [
            {
                "symbol": "MISSME",
                "token_address": "0xmiss",
                "debot_url": "https://app.debot.ai/token/eth/0xmiss",
                "market_cap_usd": 120_000.0,
                "liquidity_usd": 20_000.0,
                "m5_change_pct": 180.0,
                "one_minute_diff_pct": 12.0,
                "m5_buys": 30,
                "holder_count": 150,
                "alert_action": "",
                "report_gate_source": "dex_ignition",
                "report_gate_hits": ["dex_ignition"],
                "forward_audit_action": "SHADOW_M5_120",
                "forward_audit_reason": "strong_m5_not_enter_100",
            },
            {
                "symbol": "LOWHOLD",
                "token_address": "0xlowhold",
                "debot_url": "https://app.debot.ai/token/eth/0xlowhold",
                "market_cap_usd": 20_000.0,
                "liquidity_usd": 20_000.0,
                "m5_change_pct": 500.0,
                "m5_buys": 30,
                "holder_count": 20,
                "alert_action": "",
                "report_gate_source": "dex_ignition",
                "report_gate_hits": ["dex_ignition"],
            },
        ]

    payload = monitor.snapshot()

    assert payload["gold_like_unalerted"] == [
        {
            "symbol": "MISSME",
            "token_address": "0xmiss",
            "debot_url": "https://app.debot.ai/token/eth/0xmiss",
            "market_cap_usd": 120_000.0,
            "liquidity_usd": 20_000.0,
            "m5_change_pct": 180.0,
            "one_minute_diff_pct": 12.0,
            "m5_buys": 30,
            "holder_count": 150,
            "report_gate_source": "dex_ignition",
            "report_gate_hits": ["dex_ignition"],
            "enter_100_blockers": [
                "already_reached_100pct_change",
                "market_cap_usd_gt_50000",
                "high_m5_midcap_confirmation_missing",
            ],
        }
    ]
