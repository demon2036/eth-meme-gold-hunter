import json

def test_live_monitor_snapshot_reads_gold_hunter_daemon_export(monkeypatch, tmp_path) -> None:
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
    monitor.board = [
        {
            "token_address": "0x7777777777777777777777777777777777777777",
            "pair_address": "0x8888888888888888888888888888888888888888",
            "symbol": "SEEN",
            "market_cap_usd": 11_000.0,
            "report_gate_source": "dex_rank_m5",
            "enter_100_blockers": ["m5_buys_lt_5"],
        }
    ]
    gold_dir = output_root / "gold_hunter"
    gold_dir.mkdir(parents=True)
    (gold_dir / "state.json").write_text(
        json.dumps({"last_tick_ts": 1234, "runtime_status": "ok", "strategy_version": "test_strategy"}),
        encoding="utf-8",
    )
    (gold_dir / "metrics.json").write_text(
        json.dumps({"total_formal_alerts": 7, "achievers_seen_count": 3, "strategy_version": "test_strategy"}),
        encoding="utf-8",
    )

    payload = monitor.snapshot()

    assert payload["gold_hunter_export"]["ok"] is True
    assert payload["gold_hunter_export"]["metrics"]["total_formal_alerts"] == 7
    assert payload["gold_hunter_export"]["state"]["last_tick_ts"] == 1234
    assert set(payload["snapshot_timings_sec"]) >= {
        "outcomes",
        "strict_outcomes",
        "forward_audits",
        "backtests",
        "board_payload",
        "live_gainer_recall",
        "coverage_lists",
        "gold_hunter_load",
        "write_state",
    }


def test_gold_hunter_export_exposes_snapshot_gold_alerts(tmp_path) -> None:
    from dexscreen.live_monitor_gold_hunter import load_gold_hunter_export

    gold_dir = tmp_path / "gold_hunter"
    gold_dir.mkdir()
    (gold_dir / "state.json").write_text(json.dumps({"last_tick_ts": 1234}), encoding="utf-8")
    (gold_dir / "metrics.json").write_text(
        json.dumps({"snapshot_gold_alerts_count": 2, "snapshot_gold_uncovered_count": 2}),
        encoding="utf-8",
    )
    (gold_dir / "snapshot_gold_alerts.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"symbol": "BIG", "gain_x": 20.0, "severity": "critical"}),
                json.dumps({"symbol": "MID", "gain_x": 5.0, "severity": "high"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    payload = load_gold_hunter_export(gold_dir)

    assert payload["snapshot_gold_alerts_count"] == 2
    assert payload["snapshot_gold_uncovered_count"] == 2
    assert [row["symbol"] for row in payload["top_snapshot_gold_alerts"]] == ["BIG", "MID"]
