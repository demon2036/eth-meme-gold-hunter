import json
import sqlite3
from pathlib import Path

from dexscreen.live_gainer_audit import audit_token


TOKEN = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def create_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE snapshots("
        "pool_address TEXT, ts INTEGER, token_address TEXT, symbol TEXT, token_name TEXT, "
        "price_usd REAL, market_cap_usd REAL, fdv_usd REAL, liquidity_usd REAL, "
        "volume_m5_usd REAL, volume_h1_usd REAL, price_change_m5_pct REAL, "
        "price_change_h1_pct REAL, tx_buys_m5 INTEGER, tx_sells_m5 INTEGER, "
        "normalized_total_supply REAL, raw_json TEXT, price_change_h6_pct REAL)"
    )
    conn.execute(
        "CREATE TABLE alerts("
        "detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, "
        "market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, window_end_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, peak_market_cap_ts INTEGER, "
        "gain_pct REAL, evaluated_at_ts INTEGER, holder_count INTEGER, gold_dog_success INTEGER, "
        "gold_dog_status TEXT, window_end_ts_6h INTEGER, status_6h TEXT, success_6h INTEGER, "
        "peak_market_cap_usd_6h REAL, peak_market_cap_ts_6h INTEGER, gain_pct_6h REAL, "
        "evaluated_at_ts_6h INTEGER, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    return conn


def insert_snapshot(
    conn: sqlite3.Connection,
    *,
    ts: int,
    market_cap: float,
    m5: float,
    h1: float = 0.0,
    h6: float = 0.0,
    buys: int = 0,
) -> None:
    conn.execute(
        "INSERT INTO snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "0xpool",
            ts,
            TOKEN,
            "TEST",
            "Test Token",
            0.001,
            market_cap,
            market_cap,
            10_000.0,
            100.0,
            1_000.0,
            m5,
            h1,
            buys,
            0,
            None,
            "{}",
            h6,
        ),
    )


def insert_enter_100_alert(conn: sqlite3.Connection, *, trigger_ts: int, market_cap: float) -> None:
    payload = {
        "symbol": "TEST",
        "holder_count": 150,
        "report_gate_hits": ["dex_ignition", "ENTER_100"],
        "alert_action": "ENTER_100",
    }
    conn.execute(
        "INSERT INTO alerts VALUES (?,?,?,?,?,?)",
        ("ENTER_100", "0xpool", TOKEN, trigger_ts, market_cap, json.dumps(payload)),
    )
    conn.execute(
        "INSERT INTO alert_outcomes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "ENTER_100",
            "0xpool",
            trigger_ts,
            trigger_ts + 3600,
            "hit_100",
            1,
            250_000.0,
            trigger_ts + 1800,
            120.0,
            trigger_ts + 3600,
            150,
            1,
            "gold_dog_hit",
            trigger_ts + 21600,
            "hit_100",
            1,
            300_000.0,
            trigger_ts + 7200,
            180.0,
            trigger_ts + 21600,
            1,
            "gold_dog_hit",
        ),
    )


def test_audit_token_classifies_enter100_before_first_100pct(tmp_path: Path) -> None:
    conn = create_db(tmp_path / "dexscreen.db")
    insert_snapshot(conn, ts=100, market_cap=12_000.0, m5=55.0, buys=8)
    insert_snapshot(conn, ts=200, market_cap=130_000.0, m5=140.0, h1=140.0, buys=30)
    insert_enter_100_alert(conn, trigger_ts=150, market_cap=18_000.0)
    conn.commit()

    audit = audit_token(conn, TOKEN)

    assert audit["classification"] == "enter100_before_100pct"
    assert audit["debot_url"] == f"https://app.debot.ai/token/eth/{TOKEN}"
    assert audit["best_pre100_snapshot"]["market_cap_usd"] == 12_000.0
    assert audit["first_enter100_alert"]["alert_market_cap_usd"] == 18_000.0
    assert audit["first_enter100_alert"]["peak_market_cap_usd_1h"] == 250_000.0
    assert audit["max_snapshot_market_cap_usd"] == 130_000.0


def test_audit_token_classifies_missing_enter100_with_pre100_window(tmp_path: Path) -> None:
    conn = create_db(tmp_path / "dexscreen.db")
    insert_snapshot(conn, ts=100, market_cap=40_000.0, m5=70.0, h1=80.0, buys=9)
    insert_snapshot(conn, ts=200, market_cap=120_000.0, m5=20.0, h1=130.0, buys=3)
    conn.commit()

    audit = audit_token(conn, TOKEN)

    assert audit["classification"] == "missed_pre100_window"
    assert audit["best_pre100_snapshot"]["market_cap_usd"] == 40_000.0
    assert audit["first_100pct_snapshot"]["market_cap_usd"] == 120_000.0
    assert audit["first_enter100_alert"] is None


def test_audit_token_ignores_retrace_pre100_after_first_100pct(tmp_path: Path) -> None:
    conn = create_db(tmp_path / "dexscreen.db")
    insert_snapshot(conn, ts=100, market_cap=20_000.0, m5=150.0, h1=150.0, buys=20)
    insert_snapshot(conn, ts=200, market_cap=18_000.0, m5=30.0, h1=20.0, buys=8)
    conn.commit()

    audit = audit_token(conn, TOKEN)

    assert audit["classification"] == "first_seen_after_100pct"
    assert audit["best_pre100_snapshot"] is None
