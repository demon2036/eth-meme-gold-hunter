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


def test_snapshot_persists_safe_runtime_state_into_live_state_file(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")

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
    token = "0xpersist"
    with monitor.lock:
        monitor.report_states[token] = lm.ReportState(
            token_address=token,
            status="done",
            created_at=1,
            updated_at=2,
            finished_at=3,
            report_excerpt="ALERT: ENTER_SMALL",
            agent_decision="ENTER_SMALL",
            trigger_snapshot={"token_address": token, "m5_change_pct": 180.0},
        )
        monitor.report_states["0xqueued"] = lm.ReportState(token_address="0xqueued", status="queued")
        monitor.adjudication_states[token] = lm.AdjudicationState(
            token_address=token,
            candidate_class="boundary_formal",
            status="done",
            decision="allow_formal",
            adjudicator_result="fast_prefetch_allow",
            trigger_snapshot={"token_address": token, "market_cap_usd": 42_000.0},
        )
        monitor.adjudication_states["0xrunning"] = lm.AdjudicationState(token_address="0xrunning", status="running")

    payload = monitor.snapshot()

    assert set(payload["runtime_state"]["report_states"]) == {token}
    assert set(payload["runtime_state"]["adjudication_states"]) == {token}
    assert payload["runtime_state"]["report_states"][token]["trigger_snapshot"]["m5_change_pct"] == 180.0
    persisted = json.loads((output_root / "live_state.json").read_text(encoding="utf-8"))
    assert set(persisted["runtime_state"]["report_states"]) == {token}
    assert set(persisted["runtime_state"]["adjudication_states"]) == {token}


def test_live_monitor_restores_done_runtime_state_and_avoids_pending_narrative(monkeypatch, tmp_path) -> None:
    import dexscreen.live_monitor as lm
    from dexscreen.live_monitor_narrative_adjudication import ALLOW_FORMAL_DECISION, BOUNDARY_FORMAL_CLASS
    from dexscreen.store import DexscreenStore

    output_root = tmp_path / "output"
    monkeypatch.setattr(lm, "OUTPUT_ROOT", output_root)
    monkeypatch.setattr(lm, "LIVE_STATE_PATH", output_root / "live_state.json")
    monkeypatch.setattr(lm, "REPORT_ROOT", tmp_path / "runs")
    monkeypatch.setattr(lm, "REPORT_MIRROR_ROOT", output_root / "reports")
    output_root.mkdir(parents=True, exist_ok=True)

    token = "0xrestore"
    (output_root / "live_state.json").write_text(
        json.dumps(
            {
                "runtime_state": {
                    "report_states": {
                        token: {
                            "token_address": token,
                            "status": "done",
                            "report_excerpt": "ALERT: ENTER_SMALL",
                            "agent_decision": "ENTER_SMALL",
                            "trigger_snapshot": {"token_address": token, "m5_change_pct": 160.0},
                        },
                        "0xskip": {"token_address": "0xskip", "status": "queued"},
                    },
                    "adjudication_states": {
                        token: {
                            "token_address": token,
                            "candidate_class": BOUNDARY_FORMAL_CLASS,
                            "status": "done",
                            "decision": ALLOW_FORMAL_DECISION,
                            "adjudicator_result": "fast_prefetch_allow",
                            "trigger_snapshot": {"token_address": token, "market_cap_usd": 47_000.0},
                        },
                        "0xpending": {"token_address": "0xpending", "status": "queued"},
                    },
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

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

    assert set(monitor.report_states) == {token}
    assert set(monitor.adjudication_states) == {token}
    assert monitor.report_states[token].trigger_snapshot["m5_change_pct"] == 160.0
    assert monitor.adjudication_states[token].decision == ALLOW_FORMAL_DECISION

    row = {
        "token_address": token,
        "symbol": "REST",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_rank_h1", "ENTER_100"],
        "pre_holder_follow_up_reason": "pre_holder_follow_up_holder_confirmed_still_tradeable",
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 123456,
        "market_cap_usd": 47_000.0,
        "liquidity_usd": 11_000.0,
        "m5_change_pct": 88.0,
        "m5_buys": 4,
        "holder_count": 132,
    }
    enriched = lm.enrich_board_with_alert_outcomes(
        [row],
        store=DexscreenStore(db_path),
        current_ts=123457,
        adjudication_states=monitor.adjudication_states,
    )

    assert enriched[0]["candidate_class"] == BOUNDARY_FORMAL_CLASS
    assert enriched[0]["decision_path"] == "quant_formal->narrative_allow"
    assert enriched[0]["adjudicator_result"] == "fast_prefetch_allow"
