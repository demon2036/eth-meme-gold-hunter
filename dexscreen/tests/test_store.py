import json
import sqlite3

from dexscreen.store import DexscreenStore


def test_store_configures_sqlite_busy_timeout(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    busy_timeout_ms = store.db.execute("PRAGMA busy_timeout").fetchone()[0]

    assert busy_timeout_ms >= 30_000

def test_store_deduplicates_alerts_inside_cooldown_window(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    assert store.should_emit_alert(
        detector="old_coin_revival",
        pool_address="0xpool",
        trigger_ts=1000,
        cooldown_seconds=900,
    )
    store.record_alert(
        detector="old_coin_revival",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=123456.0,
        payload={"symbol": "MJ"},
    )

    assert not store.should_emit_alert(
        detector="old_coin_revival",
        pool_address="0xpool",
        trigger_ts=1500,
        cooldown_seconds=900,
    )
    assert store.should_emit_alert(
        detector="old_coin_revival",
        pool_address="0xpool",
        trigger_ts=2000,
        cooldown_seconds=900,
    )


def test_store_get_latest_alert_for_token_returns_payload(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.record_alert(
        detector="PRE_HOLDER_GOLD_WATCH",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10_484.0,
        payload={"symbol": "LIFE", "holder_count": 34},
    )

    alert = store.get_latest_alert_for_token(token_address="0xtoken", detector="PRE_HOLDER_GOLD_WATCH")

    assert alert is not None
    assert alert["detector"] == "PRE_HOLDER_GOLD_WATCH"
    assert alert["payload"]["symbol"] == "LIFE"
    assert alert["payload"]["holder_count"] == 34


def test_store_get_latest_forward_audit_returns_payload(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10_484.0,
        payload={"symbol": "LIFE", "holder_count": 34},
    )

    audit = store.get_latest_forward_audit(pool_address="0xpool", action="PRE_HOLDER_GOLD_WATCH")

    assert audit is not None
    assert audit["action"] == "PRE_HOLDER_GOLD_WATCH"
    assert audit["payload"]["symbol"] == "LIFE"
    assert audit["payload"]["holder_count"] == 34


def test_store_get_earliest_forward_audit_returns_oldest_payload(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=24_142.0,
        payload={"symbol": "WOH", "holder_count": 18},
    )
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1100,
        market_cap_usd=69_648.0,
        payload={"symbol": "WOH", "holder_count": 61},
    )

    audit = store.get_earliest_forward_audit(pool_address="0xpool", action="PRE_HOLDER_GOLD_WATCH")

    assert audit is not None
    assert audit["action"] == "PRE_HOLDER_GOLD_WATCH"
    assert audit["trigger_ts"] == 1000
    assert audit["market_cap_usd"] == 24_142.0
    assert audit["payload"]["holder_count"] == 18


def test_store_schema_creates_token_lookup_indexes(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    snapshot_indexes = {
        row["name"] for row in store.db.execute("PRAGMA index_list(snapshots)").fetchall()
    }
    alert_indexes = {row["name"] for row in store.db.execute("PRAGMA index_list(alerts)").fetchall()}

    assert "idx_snapshots_lower_token_ts" in snapshot_indexes
    assert "idx_snapshots_lower_token_market_cap" in snapshot_indexes
    assert "idx_alerts_lower_token_detector_ts" in alert_indexes


def test_store_finds_latest_snapshot_inside_lookback_window(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "market_cap_usd": 1000.0,
        "fdv_usd": 1000.0,
        "liquidity_usd": 500.0,
        "volume_m5_usd": 100.0,
        "volume_h1_usd": 1000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 1000.0,
        "raw": {},
    }
    store.insert_snapshot(ts=100, **common)
    store.insert_snapshot(ts=160, **{**common, "price_usd": 1.1})
    store.insert_snapshot(ts=250, **{**common, "price_usd": 1.2})

    snapshot = store.find_latest_snapshot_in_window(
        pool_address="0xpool",
        min_ts=120,
        max_ts=200,
    )

    assert snapshot is not None
    assert snapshot["ts"] == 160
    assert snapshot["price_usd"] == 1.1

def test_store_persists_h6_price_change_on_snapshot(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.insert_snapshot(
        pool_address="0xpool",
        ts=100,
        token_address="0xtoken",
        symbol="AAA",
        token_name="Alpha",
        price_usd=1.0,
        market_cap_usd=1000.0,
        fdv_usd=1000.0,
        liquidity_usd=500.0,
        volume_m5_usd=100.0,
        volume_h1_usd=1000.0,
        price_change_m5_pct=5.0,
        price_change_h1_pct=25.0,
        price_change_h6_pct=125.0,
        tx_buys_m5=1,
        tx_sells_m5=1,
        normalized_total_supply=1000.0,
        raw={},
    )

    snapshot = store.find_latest_snapshot_in_window(
        pool_address="0xpool",
        min_ts=100,
        max_ts=100,
    )

    assert snapshot is not None
    assert snapshot["price_change_h6_pct"] == 125.0


def test_store_persists_holder_count_on_snapshot_row(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.insert_snapshot(
        pool_address="0xpool",
        ts=100,
        token_address="0xtoken",
        symbol="AAA",
        token_name="Alpha",
        price_usd=1.0,
        market_cap_usd=1000.0,
        fdv_usd=1000.0,
        liquidity_usd=500.0,
        volume_m5_usd=100.0,
        volume_h1_usd=1000.0,
        price_change_m5_pct=5.0,
        price_change_h1_pct=25.0,
        price_change_h6_pct=125.0,
        tx_buys_m5=1,
        tx_sells_m5=1,
        normalized_total_supply=1000.0,
        raw={"holder_count": 137},
    )

    snapshot = store.find_latest_snapshot_in_window(
        pool_address="0xpool",
        min_ts=100,
        max_ts=100,
    )

    assert snapshot is not None
    assert snapshot["holder_count"] == 137


def test_store_persists_snapshot_holder_context_columns(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.insert_snapshot(
        pool_address="0xpool",
        ts=100,
        token_address="0xtoken",
        symbol="AAA",
        token_name="Alpha",
        price_usd=1.0,
        market_cap_usd=1000.0,
        fdv_usd=1000.0,
        liquidity_usd=500.0,
        volume_m5_usd=100.0,
        volume_h1_usd=1000.0,
        price_change_m5_pct=5.0,
        price_change_h1_pct=25.0,
        price_change_h6_pct=125.0,
        tx_buys_m5=1,
        tx_sells_m5=1,
        normalized_total_supply=1000.0,
        raw={
            "holder_count": 137,
            "kols": 8,
            "kol_hold_count": 3,
            "smart_wallet_count": 5,
            "report_priority_score": 8,
            "has_kol_holders": True,
            "debot_status": "ok",
            "debot_url": "https://app.debot.ai/token/eth/0xtoken",
        },
    )

    snapshot = store.find_latest_snapshot_in_window(
        pool_address="0xpool",
        min_ts=100,
        max_ts=100,
    )

    assert snapshot is not None
    assert snapshot["holder_count"] == 137
    assert snapshot["kols"] == 8
    assert snapshot["kol_hold_count"] == 3
    assert snapshot["smart_wallet_count"] == 5
    assert snapshot["report_priority_score"] == 8
    assert snapshot["has_kol_holders"] == 1
    assert snapshot["debot_status"] == "ok"
    assert snapshot["debot_url"] == "https://app.debot.ai/token/eth/0xtoken"


def test_store_find_max_holder_count_in_window_prefers_structured_column(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    store.insert_snapshot(
        pool_address="0xpool",
        ts=100,
        token_address="0xtoken",
        symbol="AAA",
        token_name="Alpha",
        price_usd=1.0,
        market_cap_usd=1000.0,
        fdv_usd=1000.0,
        liquidity_usd=500.0,
        volume_m5_usd=100.0,
        volume_h1_usd=1000.0,
        price_change_m5_pct=5.0,
        price_change_h1_pct=25.0,
        price_change_h6_pct=125.0,
        tx_buys_m5=1,
        tx_sells_m5=1,
        normalized_total_supply=1000.0,
        raw={"holder_count": 137},
    )
    store.db.execute("UPDATE snapshots SET holder_count=222 WHERE pool_address='0xpool' AND ts=100")
    store.db.commit()

    assert store.find_max_holder_count_in_window(
        pool_address="0xpool",
        min_ts=100,
        max_ts=100,
    ) == 222


def test_store_backfills_holder_count_column_from_raw_json_for_old_snapshots(tmp_path) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE snapshots ("
        "pool_address TEXT NOT NULL, ts INTEGER NOT NULL, token_address TEXT, symbol TEXT, token_name TEXT, "
        "price_usd REAL NOT NULL, market_cap_usd REAL, fdv_usd REAL, liquidity_usd REAL, "
        "volume_m5_usd REAL, volume_h1_usd REAL, price_change_m5_pct REAL, price_change_h1_pct REAL, "
        "price_change_h6_pct REAL, tx_buys_m5 INTEGER, tx_sells_m5 INTEGER, normalized_total_supply REAL, "
        "raw_json TEXT NOT NULL DEFAULT '{}', PRIMARY KEY (pool_address, ts)"
        ")"
    )
    conn.execute(
        "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xpool",
            100,
            "0xtoken",
            "AAA",
            "Alpha",
            1.0,
            1000.0,
            1000.0,
            500.0,
            100.0,
            1000.0,
            5.0,
            25.0,
            125.0,
            1,
            1,
            1000.0,
            json.dumps({"holder_count": 144}),
        ),
    )
    conn.commit()
    conn.close()

    store = DexscreenStore(db_path)
    snapshot = store.find_latest_snapshot_in_window(pool_address="0xpool", min_ts=100, max_ts=100)

    assert snapshot is not None
    assert snapshot["holder_count"] == 144


def test_store_backfills_snapshot_holder_context_columns_from_raw_json_for_old_snapshots(tmp_path) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE snapshots ("
        "pool_address TEXT NOT NULL, ts INTEGER NOT NULL, token_address TEXT, symbol TEXT, token_name TEXT, "
        "price_usd REAL NOT NULL, market_cap_usd REAL, fdv_usd REAL, liquidity_usd REAL, "
        "volume_m5_usd REAL, volume_h1_usd REAL, price_change_m5_pct REAL, price_change_h1_pct REAL, "
        "price_change_h6_pct REAL, tx_buys_m5 INTEGER, tx_sells_m5 INTEGER, normalized_total_supply REAL, "
        "raw_json TEXT NOT NULL DEFAULT '{}', PRIMARY KEY (pool_address, ts)"
        ")"
    )
    conn.execute(
        "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "0xpool",
            100,
            "0xtoken",
            "AAA",
            "Alpha",
            1.0,
            1000.0,
            1000.0,
            500.0,
            100.0,
            1000.0,
            5.0,
            25.0,
            125.0,
            1,
            1,
            1000.0,
            json.dumps(
                {
                    "holder_count": 144,
                    "kols": 9,
                    "kol_hold_count": 2,
                    "smart_wallet_count": 4,
                    "report_priority_score": 9,
                    "has_kol_holders": True,
                    "debot_status": "ok",
                    "debot_url": "https://app.debot.ai/token/eth/0xtoken",
                }
            ),
        ),
    )
    conn.commit()
    conn.close()

    store = DexscreenStore(db_path)
    snapshot = store.find_latest_snapshot_in_window(pool_address="0xpool", min_ts=100, max_ts=100)

    assert snapshot is not None
    assert snapshot["holder_count"] == 144
    assert snapshot["kols"] == 9
    assert snapshot["kol_hold_count"] == 2
    assert snapshot["smart_wallet_count"] == 4
    assert snapshot["report_priority_score"] == 9
    assert snapshot["has_kol_holders"] == 1
    assert snapshot["debot_status"] == "ok"
    assert snapshot["debot_url"] == "https://app.debot.ai/token/eth/0xtoken"
