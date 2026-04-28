import json
import sqlite3

from dexscreen.gold_hunter import export_gold_hunter_state
from dexscreen.store import DexscreenStore
from dexscreen.tests.gold_hunter_support import insert_snapshot, jsonl


def test_export_gold_hunter_state_scans_recent_snapshots_for_new_achievers(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    store = DexscreenStore(db_path)
    token = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pool = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    insert_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=10_000.0, holder_count=150)
    insert_snapshot(store, pool=pool, token=token, ts=1_300, market_cap=25_000.0, holder_count=150)

    export_gold_hunter_state(
        {
            "runtime_status": "ok",
            "last_error": "",
            "last_refresh_at": 1_300,
            "next_refresh_at": 1_360,
            "scan_interval_sec": 60,
            "board": [],
            "late_gold_watch": [],
            "gold_like_unalerted": [],
            "live_gainer_recall": {"misses": []},
        },
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=1_300,
    )

    achievers = jsonl(tmp_path / "gold_hunter" / "achievers_seen.jsonl")
    assert len(achievers) == 1
    assert achievers[0]["achiever_id"] == f"1h_2x:{pool}:1000"
    assert achievers[0]["token_address"] == token
    assert achievers[0]["reference_mc"] == 10_000.0
    assert achievers[0]["peak_mc_1h"] == 25_000.0
    assert achievers[0]["coverage_status"] == "FN"
    assert achievers[0]["source"] == "snapshot_scan"
    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["fn_count"] == 1
    assert metrics["achievers_seen_count"] == 1
    assert metrics["achievers_covered_count"] == 0

    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT coverage_status, source FROM achievers_seen WHERE achiever_id=?", (f"1h_2x:{pool}:1000",)).fetchone()
    assert row == ("FN", "snapshot_scan")

    export_gold_hunter_state(
        {
            "runtime_status": "ok",
            "last_error": "",
            "last_refresh_at": 1_300,
            "next_refresh_at": 1_360,
            "scan_interval_sec": 60,
            "board": [],
            "late_gold_watch": [],
            "gold_like_unalerted": [],
            "live_gainer_recall": {"misses": []},
        },
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=1_300,
    )
    assert len(jsonl(tmp_path / "gold_hunter" / "achievers_seen.jsonl")) == 1
    assert conn.execute("SELECT COUNT(*) FROM achievers_seen").fetchone()[0] == 1


def test_export_gold_hunter_state_forces_uncovered_snapshot_gold_alert(tmp_path) -> None:
    db_path = tmp_path / "dexscreen.db"
    store = DexscreenStore(db_path)
    token = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    pool = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    insert_snapshot(store, pool=pool, token=token, ts=1_000, market_cap=10_000.0, holder_count=150)
    insert_snapshot(store, pool=pool, token=token, ts=1_300, market_cap=250_000.0, holder_count=150)

    export_gold_hunter_state(
        {
            "runtime_status": "ok",
            "last_error": "",
            "last_refresh_at": 1_300,
            "next_refresh_at": 1_360,
            "scan_interval_sec": 60,
            "board": [],
            "late_gold_watch": [],
            "gold_like_unalerted": [],
            "live_gainer_recall": {"misses": []},
        },
        db_path=db_path,
        output_dir=tmp_path / "gold_hunter",
        current_ts=1_300,
    )

    alerts = jsonl(tmp_path / "gold_hunter" / "snapshot_gold_alerts.jsonl")
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["token_address"] == token
    assert alert["pair_address"] == pool
    assert alert["debot_url"] == f"https://app.debot.ai/token/eth/{token}"
    assert alert["reference_mc"] == 10_000.0
    assert alert["historical_peak_mc"] == 250_000.0
    assert alert["gain_x"] == 25.0
    assert alert["gain_pct"] == 2400.0
    assert alert["coverage_status"] == "FN"
    assert alert["severity"] == "critical"

    metrics = json.loads((tmp_path / "gold_hunter" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["snapshot_gold_alerts_count"] == 1
    assert metrics["snapshot_gold_uncovered_count"] == 1
