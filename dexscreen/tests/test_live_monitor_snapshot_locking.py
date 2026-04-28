import json


def test_scan_once_writes_snapshot_after_releasing_state_lock(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "PROMO_JSON", output_root / "eth_promo_live.json")
    monkeypatch.setattr(lm, "PROMO_HTML", output_root / "eth_promo_live.html")
    monkeypatch.setattr(lm, "IGNITION_JSON", output_root / "eth_ignition_live.json")
    monkeypatch.setattr(lm, "MOVERS_JSON", output_root / "movers_live.json")
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")
    monkeypatch.setattr(
        lm,
        "scan_eth_promos",
        lambda _args: {"matches": [], "scanned_at_utc": "2026-04-27T03:00:00Z", "match_count": 0},
    )
    monkeypatch.setattr(
        lm,
        "scan_eth_ignition",
        lambda _args: {"matches": [], "scanned_at_utc": "2026-04-27T03:00:00Z", "match_count": 0},
    )
    monkeypatch.setattr(
        lm,
        "scan_eth_board_rankings",
        lambda timeout=0: {"matches": [], "scanned_at_utc": "2026-04-27T03:00:00Z", "candidate_count": 0},
    )
    monkeypatch.setattr(lm, "poll_movers_once", lambda _config: [])
    monkeypatch.setattr(lm, "enrich_board_with_alert_outcomes", lambda rows, *, store, current_ts, **kwargs: rows)

    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "rpc_url": "https://eth.drpc.org",
                "db_path": str(tmp_path / "dexscreen.db"),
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

    def snapshot_guard() -> dict:
        assert not monitor.lock._is_owned()
        return {}

    monitor.snapshot = snapshot_guard
    monitor._scan_once()
    assert monitor.last_scan_duration_sec >= 0
    assert set(monitor.last_source_timings_sec) >= {
        "promo",
        "ignition",
        "board_rankings",
        "movers",
        "merge_enrich",
    }


def test_cached_snapshot_returns_last_payload_without_recomputing() -> None:
    from dexscreen.live_monitor import LiveMonitor

    monitor = LiveMonitor.__new__(LiveMonitor)
    monitor.last_snapshot_payload = {"ok": True, "runtime_status": "ok", "board": [{"symbol": "FAST"}]}

    def fail_snapshot() -> dict:
        raise AssertionError("api reads must not recompute heavy snapshots")

    monitor.snapshot = fail_snapshot
    assert monitor.cached_snapshot()["board"][0]["symbol"] == "FAST"
