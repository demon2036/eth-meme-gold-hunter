from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_live_monitor_enqueues_new_candidate() -> None:
    from dexscreen.live_monitor import DEFAULT_CONFIG_PATH, LiveMonitor

    monitor = LiveMonitor(
        config_path=DEFAULT_CONFIG_PATH,
        host='127.0.0.1',
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    row = {
        'token_address': PROMO_TOKEN,
        'report_eligible': True,
        'alert_eligible': True,
        'alert_action': 'ENTER_100',
        'report_gate_source': 'dex_ignition',
        'report_gate_hits': ['dex_ignition', 'ENTER_100'],
        'has_kol_holders': True,
        'kol_hold_count': 2,
        'kols': 5,
        'source_tags': ['promo'],
        'latest_event_ts_ms': 123,
        'one_minute_diff_pct': 0,
        'm5_change_pct': 0,
    }
    with monitor.lock:
        assert monitor._enqueue_candidate_locked(row, source='test') is True
        assert monitor.report_states[PROMO_TOKEN].status == 'queued'
        priority, _, token = monitor.report_queue.get_nowait()
    assert token == PROMO_TOKEN
    assert priority == report_priority_tuple(row)

def test_scan_once_degrades_and_preserves_previous_source_on_failure(monkeypatch, tmp_path) -> None:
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

    response = requests.Response()
    response.status_code = 429
    response.url = "https://api.dexscreener.com/token-profiles/latest/v1"

    def promo_429(_args):
        raise requests.HTTPError(
            "429 Client Error: Too Many Requests for url: https://api.dexscreener.com/token-profiles/latest/v1",
            response=response,
        )

    monkeypatch.setattr(lm, "scan_eth_promos", promo_429)
    monkeypatch.setattr(
        lm,
        "scan_eth_ignition",
        lambda _args: {
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "match_count": 1,
            "matches": [
                {
                    "token": IGNITION_TOKEN,
                    "pair": "0xpair-fire",
                    "symbol": "FIRE",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                }
            ],
        },
    )
    monkeypatch.setattr(lm, "poll_movers_once", lambda _cfg: [])
    monkeypatch.setattr(
        lm,
        "scan_eth_board_rankings",
        lambda timeout=0: {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "candidate_count": 0},
    )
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
    monitor.latest["promo"] = {
        "scanned_at_utc": "2026-04-24T11:59:00+00:00",
        "match_count": 1,
        "matches": [{"token_address": PROMO_TOKEN, "pair": "0xpair-george", "symbol": "GEORGE"}],
    }

    monitor._scan_once()

    with monitor.lock:
        assert monitor.runtime_status == "degraded"
        assert "promo:" in monitor.last_error
        tokens = {row["token_address"] for row in monitor.board}

    assert PROMO_TOKEN in tokens
    assert IGNITION_TOKEN in tokens


def test_scan_once_degrades_on_source_payload_warnings_without_losing_matches(monkeypatch, tmp_path) -> None:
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

    monkeypatch.setattr(lm, "scan_eth_promos", lambda _args: {"matches": [], "match_count": 0, "scanned_at_utc": "2026-04-24T12:00:00+00:00"})
    monkeypatch.setattr(
        lm,
        "scan_eth_ignition",
        lambda _args: {
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "match_count": 1,
            "warnings": ["pair_fetch_failed:0xbad:429"],
            "matches": [
                {
                    "token": IGNITION_TOKEN,
                    "pair": "0xpair-fire",
                    "symbol": "FIRE",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                }
            ],
        },
    )
    monkeypatch.setattr(lm, "poll_movers_once", lambda _cfg: [])
    monkeypatch.setattr(
        lm,
        "scan_eth_board_rankings",
        lambda timeout=0: {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "candidate_count": 0},
    )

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

    monitor._scan_once()

    with monitor.lock:
        assert monitor.runtime_status == "degraded"
        assert "ignition: pair_fetch_failed:0xbad:429" in monitor.last_error
        tokens = {row["token_address"] for row in monitor.board}

    assert IGNITION_TOKEN in tokens


def test_scan_once_uses_source_specific_refresh_intervals(monkeypatch, tmp_path) -> None:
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

    now = {"value": 1_000}
    calls = {"promo": 0, "ignition": 0, "board_rankings": 0, "movers": 0}

    monkeypatch.setattr(lm.time, "time", lambda: now["value"])
    monkeypatch.setattr(
        lm,
        "scan_eth_promos",
        lambda _args: calls.__setitem__("promo", calls["promo"] + 1) or {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "match_count": 0},
    )
    monkeypatch.setattr(
        lm,
        "scan_eth_ignition",
        lambda _args: calls.__setitem__("ignition", calls["ignition"] + 1) or {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "match_count": 0},
    )
    monkeypatch.setattr(
        lm,
        "scan_eth_board_rankings",
        lambda timeout=0: calls.__setitem__("board_rankings", calls["board_rankings"] + 1) or {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "candidate_count": 0},
    )
    monkeypatch.setattr(
        lm,
        "poll_movers_once",
        lambda _cfg: calls.__setitem__("movers", calls["movers"] + 1) or [],
    )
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
        scan_interval_sec=20,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}

    monitor._scan_once()
    now["value"] = 1_020
    monitor._scan_once()
    now["value"] = 1_040
    monitor._scan_once()

    assert calls == {
        "promo": 1,
        "ignition": 2,
        "board_rankings": 3,
        "movers": 2,
    }
    assert monitor.last_source_timings_sec["promo"] == 0.0
    assert monitor.last_source_timings_sec["board_rankings"] >= 0.0


def test_scan_once_does_not_repeat_cached_source_warnings_when_source_is_skipped(monkeypatch, tmp_path) -> None:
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

    now = {"value": 1_020}
    monkeypatch.setattr(lm.time, "time", lambda: now["value"])
    monkeypatch.setattr(lm, "scan_eth_promos", lambda _args: {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "match_count": 0})
    monkeypatch.setattr(lm, "scan_eth_ignition", lambda _args: {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "match_count": 0})
    monkeypatch.setattr(lm, "scan_eth_board_rankings", lambda timeout=0: {"matches": [], "scanned_at_utc": "2026-04-24T12:00:00+00:00", "candidate_count": 0})
    monkeypatch.setattr(lm, "poll_movers_once", lambda _cfg: [])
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
        scan_interval_sec=20,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}
    monitor.latest["ignition"] = {
        "matches": [],
        "scanned_at_utc": "2026-04-24T12:00:00+00:00",
        "match_count": 0,
        "warnings": ["pair_fetch_failed:0xbad:429"],
    }
    monitor.source_last_fetched_at["ignition"] = 1_000
    monitor.source_last_fetched_at["promo"] = 1_000
    monitor.source_last_fetched_at["movers"] = 1_000
    monitor.source_last_fetched_at["board_rankings"] = 1_000

    monitor._scan_once()

    assert monitor.runtime_status == "ok"
    assert monitor.last_error == ""


def test_scan_loop_interleaves_fast_board_rank_refreshes_between_full_scans(monkeypatch) -> None:
    import dexscreen.live_monitor as lm

    monitor = _monitor_for_queue_tests()
    monitor.scan_interval_sec = 40
    now = {"value": 1_000}
    actions: list[tuple[str, int]] = []

    class FakeStopEvent:
        def __init__(self) -> None:
            self.wait_calls = 0

        def is_set(self) -> bool:
            return self.wait_calls >= 4

        def wait(self, timeout: float | None = None) -> bool:
            now["value"] += int(timeout or 0)
            self.wait_calls += 1
            return self.is_set()

    monkeypatch.setattr(lm.time, "time", lambda: now["value"])
    monitor.stop_event = FakeStopEvent()
    monitor._scan_once = lambda: actions.append(("full", now["value"]))  # type: ignore[method-assign]
    monitor._scan_board_rankings_only_once = lambda: actions.append(("board", now["value"]))  # type: ignore[attr-defined,method-assign]

    monitor._scan_loop()

    assert actions == [
        ("full", 1_000),
        ("board", 1_020),
        ("full", 1_040),
        ("board", 1_060),
    ]


def test_scan_loop_uses_explicit_fast_board_rank_refresh_override(monkeypatch) -> None:
    import dexscreen.live_monitor as lm

    monitor = _monitor_for_queue_tests()
    monitor.scan_interval_sec = 40
    now = {"value": 1_000}
    actions: list[tuple[str, int]] = []

    class FakeStopEvent:
        def __init__(self) -> None:
            self.wait_calls = 0

        def is_set(self) -> bool:
            return self.wait_calls >= 5

        def wait(self, timeout: float | None = None) -> bool:
            now["value"] += int(timeout or 0)
            self.wait_calls += 1
            return self.is_set()

    monkeypatch.setattr(lm, "DEFAULT_BOARD_FAST_REFRESH_INTERVAL_SEC", 10, raising=False)
    monkeypatch.setattr(lm.time, "time", lambda: now["value"])
    monitor.stop_event = FakeStopEvent()
    monitor._scan_once = lambda: actions.append(("full", now["value"]))  # type: ignore[method-assign]
    monitor._scan_board_rankings_only_once = lambda: actions.append(("board", now["value"]))  # type: ignore[attr-defined,method-assign]

    monitor._scan_loop()

    assert actions == [
        ("full", 1_000),
        ("board", 1_010),
        ("board", 1_020),
        ("board", 1_030),
        ("full", 1_040),
    ]


def test_scan_board_rankings_only_once_reuses_cached_non_board_sources(monkeypatch, tmp_path) -> None:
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

    now = {"value": 1_000}
    captured: dict[str, dict] = {}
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

    monkeypatch.setattr(lm.time, "time", lambda: now["value"])
    monkeypatch.setattr(
        lm,
        "scan_eth_board_rankings",
        lambda timeout=0: {
            "matches": [{"token": "0xboard", "pair": "0xpair-board", "symbol": "BOARD", "report_gate_source": "dex_rank_m5"}],
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "candidate_count": 1,
        },
    )

    def fake_merge_candidate_rows(*, promo, ignition, movers, board_rankings):
        captured["promo"] = promo
        captured["ignition"] = ignition
        captured["movers"] = movers
        captured["board_rankings"] = board_rankings
        return [{"token_address": "0xboard"}]

    monkeypatch.setattr(lm, "merge_candidate_rows", fake_merge_candidate_rows)
    monkeypatch.setattr(lm, "enrich_board_with_alert_outcomes", lambda rows, *, store, current_ts, **kwargs: rows)

    monitor = lm.LiveMonitor(
        config_path=config_path,
        host="127.0.0.1",
        port=18081,
        scan_interval_sec=40,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}
    monitor.latest["promo"] = {"matches": [{"token_address": PROMO_TOKEN}], "scanned_at_utc": "promo", "match_count": 1}
    monitor.latest["ignition"] = {"matches": [{"token": IGNITION_TOKEN}], "scanned_at_utc": "ignition", "match_count": 1}
    monitor.latest["movers"] = {"movers": [{"token_address": "0xmover"}], "generated_at": 999, "count": 1}
    monitor.source_last_fetched_at["promo"] = 111
    monitor.source_last_fetched_at["ignition"] = 222
    monitor.source_last_fetched_at["movers"] = 333

    monitor._scan_board_rankings_only_once()

    assert captured["promo"]["matches"][0]["token_address"] == PROMO_TOKEN
    assert captured["ignition"]["matches"][0]["token"] == IGNITION_TOKEN
    assert captured["movers"]["movers"][0]["token_address"] == "0xmover"
    assert captured["board_rankings"]["matches"][0]["token"] == "0xboard"
    assert monitor.source_last_fetched_at["board_rankings"] == 1_000
    assert monitor.source_last_fetched_at["promo"] == 111
    assert monitor.source_last_fetched_at["ignition"] == 222
    assert monitor.source_last_fetched_at["movers"] == 333
    assert monitor.last_source_timings_sec["promo"] == 0.0
    assert monitor.last_source_timings_sec["ignition"] == 0.0
    assert monitor.last_source_timings_sec["movers"] == 0.0

def test_scan_once_shadow_mode_uses_upstream_sources_without_direct_fetches(monkeypatch, tmp_path) -> None:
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
    monkeypatch.setenv("DEXSCREEN_UPSTREAM_LIVE_API_URL", "http://127.0.0.1:18083/api/live")

    def fail_direct_fetch(*args, **kwargs):
        raise AssertionError("shadow mode should not fetch dex sources directly")

    monkeypatch.setattr(lm, "scan_eth_promos", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_ignition", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_board_rankings", fail_direct_fetch)
    monkeypatch.setattr(lm, "poll_movers_once", fail_direct_fetch)

    upstream_payload = {
        "sources": {
            "promo": {
                "matches": [{"token_address": PROMO_TOKEN, "pair": "0xpair-promo", "symbol": "PROMO"}],
                "scanned_at_utc": "2026-04-28T12:00:00+00:00",
                "match_count": 1,
            },
            "ignition": {
                "matches": [
                    {
                        "token": IGNITION_TOKEN,
                        "pair": "0xpair-fire",
                        "symbol": "FIRE",
                        "report_eligible": True,
                        "report_gate_source": "dex_ignition",
                        "report_gate": {"price_change_m5_gt": 15.0},
                    }
                ],
                "scanned_at_utc": "2026-04-28T12:00:01+00:00",
                "match_count": 1,
            },
            "board_rankings": {
                "matches": [
                    {
                        "token": "0xrank",
                        "pair": "0xpair-rank",
                        "symbol": "RANK",
                        "timeframe": "m5",
                        "report_gate_source": "dex_rank_m5",
                    }
                ],
                "scanned_at_utc": "2026-04-28T12:00:02+00:00",
                "candidate_count": 1,
            },
            "movers": {
                "movers": [{"token_address": "0xmover", "pool_address": "0xpair-mover", "symbol": "MOVE", "one_minute_diff_pct": 42.0}],
                "generated_at": 1_714_305_600,
                "count": 1,
            },
        }
    }

    monkeypatch.setattr(lm, "fetch_json", lambda session, url: upstream_payload)
    captured = {}

    def fake_merge_candidate_rows(*, promo, ignition, movers, board_rankings):
        captured["promo"] = promo
        captured["ignition"] = ignition
        captured["movers"] = movers
        captured["board_rankings"] = board_rankings
        return [{"token_address": "0xmerged", "symbol": "MERGED"}]

    monkeypatch.setattr(lm, "merge_candidate_rows", fake_merge_candidate_rows)
    monkeypatch.setattr(
        lm,
        "enrich_board_with_alert_outcomes",
        lambda rows, *, store, current_ts, adjudication_states=None, adjudication_scheduler=None: rows,
    )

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
        scan_interval_sec=40,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}

    monitor._scan_once()

    assert captured["promo"]["matches"][0]["token_address"] == PROMO_TOKEN
    assert captured["ignition"]["matches"][0]["token"] == IGNITION_TOKEN
    assert captured["board_rankings"]["matches"][0]["token"] == "0xrank"
    assert captured["movers"]["movers"][0]["token_address"] == "0xmover"
    assert monitor.latest["promo"]["matches"][0]["token_address"] == PROMO_TOKEN
    assert monitor.runtime_status == "ok"
    assert monitor.last_error == ""
    assert monitor.last_source_timings_sec["shadow_upstream_fetch"] >= 0.0


def test_scan_once_shadow_mode_rebuilds_sources_from_board_and_strips_upstream_local_fields(monkeypatch, tmp_path) -> None:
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
    monkeypatch.setenv("DEXSCREEN_UPSTREAM_LIVE_API_URL", "http://127.0.0.1:18083/api/live")

    def fail_direct_fetch(*args, **kwargs):
        raise AssertionError("shadow mode should not fetch dex sources directly")

    monkeypatch.setattr(lm, "scan_eth_promos", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_ignition", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_board_rankings", fail_direct_fetch)
    monkeypatch.setattr(lm, "poll_movers_once", fail_direct_fetch)

    upstream_payload = {
        "board": [
            {
                "token_address": IGNITION_TOKEN,
                "pair_address": "0xpair-board",
                "candidate_class": "promotable_near_miss",
                "decision_path": "near_miss->narrative_reject",
                "adjudicator_result": "fast_prefetch_no_promote",
                "strategy_branch": "mainline/quant-baseline",
                "strategy_experiment_id": "baseline.quant",
                "adjudicator_mode": "boundary_only",
                "report": {"status": "done"},
                "source_rows": {
                    "ignition": {
                        "token": IGNITION_TOKEN,
                        "pair": "0xpair-board",
                        "symbol": "BOARD",
                        "report_eligible": True,
                        "report_gate_source": "dex_ignition",
                        "report_gate": {"price_change_m5_gt": 15.0},
                        "candidate_class": "promotable_near_miss",
                        "decision_path": "near_miss->narrative_reject",
                        "adjudicator_result": "fast_prefetch_no_promote",
                        "strategy_branch": "mainline/quant-baseline",
                        "report": {"status": "done"},
                    }
                },
            }
        ]
    }

    monkeypatch.setattr(lm, "fetch_json", lambda session, url: upstream_payload)
    captured = {}

    def fake_merge_candidate_rows(*, promo, ignition, movers, board_rankings):
        captured["promo"] = promo
        captured["ignition"] = ignition
        captured["movers"] = movers
        captured["board_rankings"] = board_rankings
        return [{"token_address": "0xmerged", "symbol": "MERGED"}]

    monkeypatch.setattr(lm, "merge_candidate_rows", fake_merge_candidate_rows)
    monkeypatch.setattr(
        lm,
        "enrich_board_with_alert_outcomes",
        lambda rows, *, store, current_ts, adjudication_states=None, adjudication_scheduler=None: rows,
    )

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
        scan_interval_sec=40,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}

    monitor._scan_once()

    rebuilt_row = captured["ignition"]["matches"][0]
    assert rebuilt_row["token"] == IGNITION_TOKEN
    assert "report" not in rebuilt_row
    assert "candidate_class" not in rebuilt_row
    assert "decision_path" not in rebuilt_row
    assert "adjudicator_result" not in rebuilt_row
    assert "strategy_branch" not in rebuilt_row
    assert monitor.latest["ignition"]["matches"][0]["token"] == IGNITION_TOKEN


def test_scan_board_rankings_only_once_shadow_mode_uses_upstream_payload(monkeypatch, tmp_path) -> None:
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
    monkeypatch.setenv("DEXSCREEN_UPSTREAM_LIVE_API_URL", "http://127.0.0.1:18083/api/live")

    def fail_direct_fetch(*args, **kwargs):
        raise AssertionError("shadow mode should not fetch dex sources directly")

    monkeypatch.setattr(lm, "scan_eth_promos", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_ignition", fail_direct_fetch)
    monkeypatch.setattr(lm, "scan_eth_board_rankings", fail_direct_fetch)
    monkeypatch.setattr(lm, "poll_movers_once", fail_direct_fetch)

    upstream_payload = {
        "sources": {
            "promo": {"matches": [{"token_address": PROMO_TOKEN}], "scanned_at_utc": "promo", "match_count": 1},
            "ignition": {"matches": [{"token": IGNITION_TOKEN}], "scanned_at_utc": "ignition", "match_count": 1},
            "board_rankings": {
                "matches": [{"token": "0xboard", "pair": "0xpair-board", "symbol": "BOARD", "report_gate_source": "dex_rank_m5"}],
                "scanned_at_utc": "board",
                "candidate_count": 1,
            },
            "movers": {"movers": [{"token_address": "0xmover", "pool_address": "0xpair-mover"}], "generated_at": 999, "count": 1},
        }
    }

    monkeypatch.setattr(lm, "fetch_json", lambda session, url: upstream_payload)
    captured = {}

    def fake_merge_candidate_rows(*, promo, ignition, movers, board_rankings):
        captured["promo"] = promo
        captured["ignition"] = ignition
        captured["movers"] = movers
        captured["board_rankings"] = board_rankings
        return [{"token_address": "0xboard", "symbol": "BOARD"}]

    monkeypatch.setattr(lm, "merge_candidate_rows", fake_merge_candidate_rows)
    monkeypatch.setattr(
        lm,
        "enrich_board_with_alert_outcomes",
        lambda rows, *, store, current_ts, adjudication_states=None, adjudication_scheduler=None: rows,
    )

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
        scan_interval_sec=40,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.snapshot = lambda: {}

    monitor._scan_board_rankings_only_once()

    assert captured["promo"]["matches"][0]["token_address"] == PROMO_TOKEN
    assert captured["ignition"]["matches"][0]["token"] == IGNITION_TOKEN
    assert captured["board_rankings"]["matches"][0]["token"] == "0xboard"
    assert captured["movers"]["movers"][0]["token_address"] == "0xmover"
    assert monitor.runtime_status == "ok"
    assert monitor.last_source_timings_sec["shadow_upstream_fetch"] >= 0.0


def test_auto_enqueue_only_queues_report_eligible_ignition_rows() -> None:
    monitor = _monitor_for_queue_tests()
    eligible = '0x3333333333333333333333333333333333333333'
    ineligible = '0x4444444444444444444444444444444444444444'

    with monitor.lock:
        monitor._auto_enqueue_locked([_queue_row(ineligible, eligible=False), _queue_row(eligible, eligible=True)])

    assert ineligible not in monitor.report_states or monitor.report_states[ineligible].status != 'queued'
    assert monitor.report_states[eligible].status == 'queued'
    _, _, queued_token = monitor.report_queue.get_nowait()
    assert queued_token == eligible

def test_auto_enqueue_skips_rows_that_are_only_context_eligible() -> None:
    monitor = _monitor_for_queue_tests()
    context_only = '0x9999000000000000000000000000000000000000'
    row = _queue_row(context_only, eligible=True)
    row['alert_eligible'] = False

    with monitor.lock:
        monitor._auto_enqueue_locked([row])

    assert context_only not in monitor.report_states or monitor.report_states[context_only].status != 'queued'

def test_auto_enqueue_skips_plain_ignition_and_late_watch_noise() -> None:
    monitor = _monitor_for_queue_tests()
    plain = '0x1111000000000000000000000000000000000000'
    late = '0x2222000000000000000000000000000000000000'
    plain_row = _queue_row(plain, eligible=True, dispatch=False)
    late_row = _queue_row(late, eligible=True, dispatch=False)
    late_row.update({
        'alert_action': 'LATE_GOLD_WATCH',
        'report_gate_source': 'LATE_GOLD_WATCH',
        'report_gate_hits': ['dex_rank_h1', 'LATE_GOLD_WATCH'],
    })

    with monitor.lock:
        monitor._auto_enqueue_locked([plain_row, late_row])

    assert plain not in monitor.report_states or monitor.report_states[plain].status != 'queued'
    assert late not in monitor.report_states or monitor.report_states[late].status != 'queued'

def test_candidate_report_status_keeps_live_metrics_and_adds_initial_capture_reference() -> None:
    monitor = _monitor_for_queue_tests()
    token = '0x8888888888888888888888888888888888888888'
    trigger_row = _queue_row(token, eligible=True)
    trigger_row.update({
        'symbol': 'FIRE',
        'source_tags': ['ignition'],
        'm5_change_pct': 22.5,
        'report_gate': {'price_change_m5_gt': 15.0},
    })
    current_row = _queue_row(token, eligible=False)
    current_row.update({
        'symbol': 'FIRE',
        'source_tags': ['promo'],
        'm5_change_pct': 10.0,
    })

    with monitor.lock:
        assert monitor._enqueue_candidate_locked(trigger_row, source='test') is True
        payload = monitor._candidate_with_report_locked(current_row)

    assert payload['report_eligible'] is False
    assert payload['report_gate_source'] == ''
    assert payload['source_tags'] == ['promo']
    assert payload['m5_change_pct'] == 10.0
    assert payload['initial_m5_change_pct'] == 22.5
    assert payload['initial_m5_buys'] == 2
    assert payload['initial_report_gate_source'] == 'dex_ignition'
    assert payload['report']['status'] == 'queued'

def test_report_worker_cancels_when_current_row_no_longer_eligible(monkeypatch) -> None:
    monitor = _monitor_for_queue_tests()
    monitor.snapshot = lambda: {}
    token = '0x9999999999999999999999999999999999999999'
    trigger_row = _queue_row(token, eligible=True)
    trigger_row.update({
        'symbol': 'FIRE',
        'source_tags': ['ignition'],
        'm5_change_pct': 24.0,
        'report_gate': {'price_change_m5_gt': 15.0},
    })
    current_row = _queue_row(token, eligible=False)
    current_row.update({
        'symbol': 'FIRE',
        'source_tags': ['promo'],
        'm5_change_pct': 10.0,
    })
    def fake_generate_report_run(row: dict, x_ca_prefetch=None) -> dict[str, str]:
        raise AssertionError('report should not generate when current gate fails')

    monkeypatch.setattr('dexscreen.live_monitor.generate_report_run', fake_generate_report_run)

    with monitor.lock:
        assert monitor._enqueue_candidate_locked(trigger_row, source='test') is True
        monitor.board_by_token[token] = current_row

    monitor._run_report(token)

    assert monitor.report_states[token].status == 'idle'
    assert monitor.report_states[token].last_error == 'not_report_eligible_current'

def test_report_worker_uses_current_eligible_row_with_initial_capture_reference(monkeypatch) -> None:
    monitor = _monitor_for_queue_tests()
    monitor.snapshot = lambda: {}
    token = '0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
    trigger_row = _queue_row(token, eligible=True)
    trigger_row.update({
        'symbol': 'FIRE',
        'source_tags': ['ignition'],
        'm5_change_pct': 24.0,
        'm5_buys': 5,
        'report_gate': {'price_change_m5_gt': 15.0},
    })
    current_row = _queue_row(token, eligible=True)
    current_row.update({
        'symbol': 'FIRE',
        'source_tags': ['ignition', 'movers'],
        'm5_change_pct': 18.0,
        'm5_buys': 3,
    })
    captured = {}

    def fake_generate_report_run(row: dict, x_ca_prefetch=None) -> dict[str, str]:
        captured['row'] = dict(row)
        captured['x_ca_prefetch'] = x_ca_prefetch
        assert monitor.report_states[token].report_excerpt.startswith('ALERT:')
        return {
            'run_id': 'run-1',
            'run_dir': '/tmp/run-1',
            'report_path': '',
            'report_url': '/reports/run-1/report.md',
            'excerpt': 'ALERT: AVOID | 情绪触发点 = no real catalyst | 传播路径 = only launch plumbing | 交易动作 = do not buy',
        }

    monkeypatch.setattr(
        'dexscreen.live_monitor.prefetch_x_ca_evidence',
        lambda row, summary: {
            'status': 'ok',
            'results': [
                {
                    'classification_hint': 'CA_call/distribution_candidate',
                    'article_time': '2026-04-25T01:00:00+00:00',
                    'handle': 'kol',
                    'text': '0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb ERC-69 experimental standard',
                }
            ],
        },
    )
    monkeypatch.setattr('dexscreen.live_monitor.generate_report_run', fake_generate_report_run)

    with monitor.lock:
        assert monitor._enqueue_candidate_locked(trigger_row, source='test') is True
        monitor.board_by_token[token] = current_row

    monitor._run_report(token)

    assert captured['row']['report_eligible'] is True
    assert captured['row']['source_tags'] == ['ignition', 'movers']
    assert captured['row']['m5_change_pct'] == 18.0
    assert captured['row']['initial_m5_change_pct'] == 24.0
    assert captured['row']['initial_m5_buys'] == 5
    assert captured['x_ca_prefetch']['status'] == 'ok'
    assert monitor.report_states[token].status == 'done'
    assert monitor.report_states[token].report_excerpt.startswith('ALERT: AVOID')
    assert monitor.report_states[token].agent_decision == 'AVOID'
    state_payload = monitor.report_states[token].as_dict()
    assert state_payload["agent_decision"] == "AVOID"
    assert state_payload["agent_narrative_trigger"] == "no real catalyst"
    assert state_payload["agent_distribution_path"] == "only launch plumbing"
    assert state_payload["agent_trade_action"] == "do not buy"

def test_report_worker_skips_queued_state_without_eligible_trigger_snapshot() -> None:
    from dexscreen.live_monitor import ReportState

    monitor = _monitor_for_queue_tests()
    monitor.snapshot = lambda: {}
    token = '0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
    current_row = _queue_row(token, eligible=False)

    with monitor.lock:
        monitor.report_states[token] = ReportState(token_address=token, status='queued')
        monitor.board_by_token[token] = current_row

    monitor._run_report(token)

    assert monitor.report_states[token].status == 'idle'
    assert monitor.report_states[token].last_error == 'not_report_eligible_current'

def test_live_monitor_ignition_args_use_approved_hard_gate_defaults() -> None:
    monitor = _monitor_for_queue_tests()

    args = monitor._ignition_args()

    assert args.min_m5_change == 15.0
    assert args.min_m5_buys == 2
    assert args.min_market_cap == 10_000.0
    assert args.min_liquidity == 5_000.0
    assert not hasattr(args, 'max_market_cap')

def test_enqueue_visible_skips_rows_that_are_not_report_eligible() -> None:
    monitor = _monitor_for_queue_tests()
    eligible = '0x5555555555555555555555555555555555555555'
    ineligible = '0x6666666666666666666666666666666666666666'

    with monitor.lock:
        monitor.board = [_queue_row(ineligible, eligible=False), _queue_row(eligible, eligible=True)]

    out = monitor.enqueue_visible()

    assert out == {'queued': 1, 'skipped': 1}
    assert ineligible not in monitor.report_states or monitor.report_states[ineligible].status != 'queued'
    assert monitor.report_states[eligible].status == 'queued'

def test_manual_enqueue_rejects_tokens_that_are_not_report_eligible() -> None:
    monitor = _monitor_for_queue_tests()
    token = '0x7777777777777777777777777777777777777777'

    out = monitor.enqueue_manual(token)

    assert out == {'ok': False, 'error': 'not_report_eligible', 'token_address': token}

def test_build_report_summary_includes_dex_gate_and_wallet_priority() -> None:
    from dexscreen.live_monitor import build_report_summary

    row = {
        "token_address": "0x3333333333333333333333333333333333333333",
        "latest_event_time": "2026-04-24T12:00:00+00:00",
        "latest_event_type": "ignition",
        "source_tags": ["ignition", "movers"],
        "report_eligible": True,
        "report_gate_source": "dex_ignition",
        "report_gate": {"price_change_m5_gt": 15.0},
        "market_cap_usd": 10_000,
        "liquidity_usd": 5_000,
        "m5_change_pct": 15.01,
        "m5_buys": 2,
        "kols": 4,
        "smart_wallet_count": 7,
        "report_priority_score": 7,
    }

    summary = build_report_summary(row)

    assert summary["report_eligible"] is True
    assert summary["report_gate_source"] == "dex_ignition"
    assert summary["report_gate_hits"] == ["dex_ignition"]
    assert summary["report_gate"] == {"price_change_m5_gt": 15.0}
    assert summary["smart_wallet_count"] == 7
    assert summary["report_priority_score"] == 7

def test_report_for_token_with_empty_report_path_returns_running_state() -> None:
    from dexscreen.live_monitor import DEFAULT_CONFIG_PATH, LiveMonitor, ReportState

    monitor = LiveMonitor(
        config_path=DEFAULT_CONFIG_PATH,
        host='127.0.0.1',
        port=18081,
        scan_interval_sec=20,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )
    monitor.report_states[PROMO_TOKEN] = ReportState(
        token_address=PROMO_TOKEN,
        status='running',
        report_path='',
    )

    payload = monitor.report_for_token(PROMO_TOKEN)

    assert payload['ok'] is True
    assert payload['status'] == 'running'
    assert payload['markdown'] == ''
