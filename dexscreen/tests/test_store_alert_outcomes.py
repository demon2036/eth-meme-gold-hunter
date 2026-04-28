from dexscreen.store import DexscreenStore


def test_store_refresh_alert_outcome_marks_hit_when_peak_market_cap_doubles_within_1h(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    store.record_alert(
        detector="dex_mover_1m",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "AAA"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=1180, market_cap_usd=140000.0, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=210000.0, **common)

    outcome = store.refresh_alert_outcome(
        detector="dex_mover_1m",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=1300,
    )

    assert outcome is not None
    assert outcome["status"] == "hit_100"
    assert outcome["success"] is True
    assert outcome["peak_market_cap_usd"] == 210000.0
    assert outcome["peak_market_cap_ts"] == 1300
    assert outcome["window_end_ts"] == 4600
    assert round(outcome["gain_pct"], 2) == 110.0

def test_store_refresh_alert_outcome_6h_preserves_1h_and_marks_late_gold_hit(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 10000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 10000.0,
        "raw": {},
    }
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "AAA", "holder_count": 150},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=10000.0, **common)
    store.insert_snapshot(ts=5000, market_cap_usd=15000.0, **common)
    store.insert_snapshot(ts=7000, market_cap_usd=220000.0, **common)

    one_h = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=4700,
    )
    six_h = store.refresh_alert_outcome_6h(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=7000,
    )

    assert one_h is not None
    assert one_h["status"] == "miss_100"
    assert six_h is not None
    assert six_h["status"] == "hit_100"
    assert six_h["window_end_ts"] == 22600
    assert six_h["peak_market_cap_usd"] == 220000.0
    assert six_h["gold_dog_success"] is True

    row = store.db.execute(
        "SELECT status, status_6h, peak_market_cap_usd, peak_market_cap_usd_6h, gold_dog_success_6h "
        "FROM alert_outcomes WHERE detector='ENTER_100' AND pool_address='0xpool' AND trigger_ts=1000"
    ).fetchone()
    assert row["status"] == "miss_100"
    assert row["status_6h"] == "hit_100"
    assert row["peak_market_cap_usd"] == 10000.0
    assert row["peak_market_cap_usd_6h"] == 220000.0
    assert row["gold_dog_success_6h"] == 1

def test_store_refresh_alert_outcome_ignores_stale_current_ts_after_later_1h_evaluation(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "AAA"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=4300, market_cap_usd=190000.0, **common)

    settled = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=5000,
    )
    stale = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=1500,
    )

    assert settled is not None
    assert stale is not None
    assert stale["status"] == "miss_100"
    assert stale["evaluated_at_ts"] == 5000
    assert stale["peak_market_cap_usd"] == 190000.0

    row = store.db.execute(
        "SELECT status, evaluated_at_ts, peak_market_cap_usd "
        "FROM alert_outcomes WHERE detector='ENTER_100' AND pool_address='0xpool' AND trigger_ts=1000"
    ).fetchone()
    assert row["status"] == "miss_100"
    assert row["evaluated_at_ts"] == 5000
    assert row["peak_market_cap_usd"] == 190000.0


def test_summarize_alert_outcomes_reuses_settled_outcomes_without_refresh(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "AAA"},
    )
    store.db.execute(
        "INSERT INTO alert_outcomes("
        "detector, pool_address, trigger_ts, window_end_ts, status, success, "
        "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
        "holder_count, gold_dog_success, gold_dog_status"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("ENTER_100", "0xpool", 1000, 4600, "miss_100", 0, 10000.0, 1000, 0.0, 5000, None, 0, "price_miss"),
    )
    store.db.commit()

    def fail_refresh(**_kwargs):
        raise AssertionError("settled outcomes should not be recalculated during summary")

    store.refresh_alert_outcome = fail_refresh

    summary = store.summarize_alert_outcomes(current_ts=30000)

    assert summary["total_alerts"] == 1
    assert summary["miss_alerts"] == 1
    assert summary["by_detector"]["ENTER_100"]["miss_alerts"] == 1

def test_store_refresh_alert_outcome_6h_ignores_stale_current_ts_after_later_6h_evaluation(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "AAA"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=20000, market_cap_usd=150000.0, **common)

    settled = store.refresh_alert_outcome_6h(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=23000,
    )
    stale = store.refresh_alert_outcome_6h(
        detector="ENTER_100",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=7000,
    )

    assert settled is not None
    assert stale is not None
    assert stale["status"] == "miss_100"
    assert stale["evaluated_at_ts"] == 23000
    assert stale["peak_market_cap_usd"] == 150000.0

    row = store.db.execute(
        "SELECT status_6h, evaluated_at_ts_6h, peak_market_cap_usd_6h "
        "FROM alert_outcomes WHERE detector='ENTER_100' AND pool_address='0xpool' AND trigger_ts=1000"
    ).fetchone()
    assert row["status_6h"] == "miss_100"
    assert row["evaluated_at_ts_6h"] == 23000
    assert row["peak_market_cap_usd_6h"] == 150000.0

def test_store_refresh_alert_outcome_stays_pending_then_misses_after_1h_and_ignores_later_peak(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 0.0,
        "price_change_h1_pct": 0.0,
        "tx_buys_m5": 1,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    store.record_alert(
        detector="dex_mover_1m",
        pool_address="0xpool",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "AAA"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=1500, market_cap_usd=150000.0, **common)
    store.insert_snapshot(ts=4300, market_cap_usd=190000.0, **common)
    store.insert_snapshot(ts=4700, market_cap_usd=260000.0, **common)

    pending = store.refresh_alert_outcome(
        detector="dex_mover_1m",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=1500,
    )
    missed = store.refresh_alert_outcome(
        detector="dex_mover_1m",
        pool_address="0xpool",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert pending is not None
    assert pending["status"] == "pending_1h"
    assert pending["success"] is False
    assert pending["peak_market_cap_usd"] == 150000.0
    assert round(pending["gain_pct"], 2) == 50.0

    assert missed is not None
    assert missed["status"] == "miss_100"
    assert missed["success"] is False
    assert missed["peak_market_cap_usd"] == 190000.0
    assert missed["peak_market_cap_ts"] == 4300
    assert round(missed["gain_pct"], 2) == 90.0
