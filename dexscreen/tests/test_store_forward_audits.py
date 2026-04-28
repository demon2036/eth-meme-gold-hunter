from dexscreen.store import DexscreenStore


def test_store_refresh_forward_audit_outcome_counts_holders_observed_after_audit(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool-shadow-late-holder",
        "token_address": "0xtoken",
        "symbol": "SHADOW",
        "token_name": "Shadow",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 10000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 120.0,
        "price_change_h1_pct": 180.0,
        "tx_buys_m5": 8,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
    }
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow-late-holder",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "SHADOW", "reason": "strong_m5_not_enter_100"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, raw={}, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=250000.0, raw={"holder_count": 137}, **common)

    outcome = store.refresh_forward_audit_outcome(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow-late-holder",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert outcome["success"] is True
    assert outcome["holder_count"] == 137
    assert outcome["gold_dog_success"] is True
    assert outcome["gold_dog_status"] == "gold_dog_hit"

def test_store_forward_audit_outcomes_do_not_pollute_formal_alert_accuracy(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "SHADOW", "holder_count": 101, "reason": "strong_m5_not_enter_100"},
    )
    common = {
        "pool_address": "0xpool-shadow",
        "token_address": "0xtoken",
        "symbol": "SHADOW",
        "token_name": "Shadow",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 10000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 120.0,
        "price_change_h1_pct": 180.0,
        "tx_buys_m5": 8,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=250000.0, **common)

    outcome = store.refresh_forward_audit_outcome(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        trigger_ts=1000,
        current_ts=5000,
    )
    formal = store.summarize_alert_outcomes(current_ts=5000)
    forward = store.summarize_forward_audits(current_ts=5000)

    assert outcome["status"] == "hit_100"
    assert outcome["gold_dog_success"] is True
    assert formal["total_alerts"] == 0
    assert forward["by_action"]["SHADOW_M5_120"]["total_alerts"] == 1
    assert forward["by_action"]["SHADOW_M5_120"]["gold_dog_hit_alerts"] == 1

def test_store_refresh_forward_audit_outcome_6h_preserves_1h_and_marks_late_gold_hit(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool-shadow",
        "token_address": "0xtoken",
        "symbol": "SHADOW",
        "token_name": "Shadow",
        "price_usd": 1.0,
        "fdv_usd": 10000.0,
        "liquidity_usd": 5000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 150.0,
        "price_change_h1_pct": 150.0,
        "tx_buys_m5": 8,
        "tx_sells_m5": 1,
        "normalized_total_supply": 10000.0,
        "raw": {},
    }
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "SHADOW", "holder_count": 150},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=10000.0, **common)
    store.insert_snapshot(ts=5000, market_cap_usd=15000.0, **common)
    store.insert_snapshot(ts=7000, market_cap_usd=220000.0, **common)

    one_h = store.refresh_forward_audit_outcome(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        trigger_ts=1000,
        current_ts=4700,
    )
    six_h = store.refresh_forward_audit_outcome_6h(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        trigger_ts=1000,
        current_ts=7000,
    )

    assert one_h is not None
    assert one_h["status"] == "miss_100"
    assert six_h is not None
    assert six_h["status"] == "hit_100"
    assert six_h["gold_dog_success"] is True

    row = store.db.execute(
        "SELECT status, status_6h, peak_market_cap_usd, peak_market_cap_usd_6h, gold_dog_success_6h "
        "FROM forward_audit_outcomes WHERE action='SHADOW_M5_120' AND pool_address='0xpool-shadow' AND trigger_ts=1000"
    ).fetchone()
    assert row["status"] == "miss_100"
    assert row["status_6h"] == "hit_100"
    assert row["peak_market_cap_usd"] == 10000.0
    assert row["peak_market_cap_usd_6h"] == 220000.0
    assert row["gold_dog_success_6h"] == 1

    summary = store.summarize_forward_audits(current_ts=7000)
    assert summary["miss_alerts"] == 1
    assert summary["six_hour"]["hit_alerts"] == 1
    assert summary["six_hour"]["gold_dog_hit_alerts"] == 1
    assert summary["six_hour"]["by_action"]["SHADOW_M5_120"]["hit_alerts"] == 1


def test_refresh_forward_audit_outcome_6h_reuses_settled_1h_outcome(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "SHADOW"},
    )
    store.db.execute(
        "INSERT INTO forward_audit_outcomes("
        "action, pool_address, trigger_ts, window_end_ts, status, success, "
        "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
        "holder_count, gold_dog_success, gold_dog_status"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("SHADOW_M5_120", "0xpool-shadow", 1000, 4600, "miss_100", 0, 10000.0, 1000, 0.0, 5000, None, 0, "price_miss"),
    )
    store.db.commit()

    def fail_refresh(**_kwargs):
        raise AssertionError("6h refresh should not recalculate settled 1h outcome")

    store.refresh_forward_audit_outcome = fail_refresh

    outcome = store.refresh_forward_audit_outcome_6h(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        trigger_ts=1000,
        current_ts=7000,
    )

    assert outcome is not None
    assert outcome["status"] == "pending_6h"
    row = store.db.execute(
        "SELECT status, status_6h FROM forward_audit_outcomes "
        "WHERE action='SHADOW_M5_120' AND pool_address='0xpool-shadow' AND trigger_ts=1000"
    ).fetchone()
    assert row["status"] == "miss_100"
    assert row["status_6h"] == "pending_6h"


def test_refresh_forward_audit_outcome_6h_reuses_pending_when_no_new_snapshot(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "SHADOW"},
    )
    store.db.execute(
        "INSERT INTO forward_audit_outcomes("
        "action, pool_address, trigger_ts, window_end_ts, status, success, "
        "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
        "holder_count, gold_dog_success, gold_dog_status, "
        "window_end_ts_6h, status_6h, success_6h, peak_market_cap_usd_6h, "
        "peak_market_cap_ts_6h, gain_pct_6h, evaluated_at_ts_6h, gold_dog_success_6h, gold_dog_status_6h"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "SHADOW_M5_120",
            "0xpool-shadow",
            1000,
            4600,
            "miss_100",
            0,
            10000.0,
            1000,
            0.0,
            5000,
            None,
            0,
            "price_miss",
            22600,
            "pending_6h",
            0,
            10000.0,
            1000,
            0.0,
            5000,
            0,
            "pending_6h",
        ),
    )
    store.db.commit()

    def fail_calculate(**_kwargs):
        raise AssertionError("pending 6h should be reused when no newer snapshot exists")

    store._calculate_market_cap_outcome = fail_calculate

    outcome = store.refresh_forward_audit_outcome_6h(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        trigger_ts=1000,
        current_ts=7000,
    )

    assert outcome is not None
    assert outcome["status"] == "pending_6h"
    assert outcome["evaluated_at_ts"] == 5000


def test_summarize_forward_audits_reuses_settled_outcomes_without_refresh(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_forward_audit(
        action="SHADOW_M5_120",
        pool_address="0xpool-shadow",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10000.0,
        payload={"symbol": "SHADOW"},
    )
    store.db.execute(
        "INSERT INTO forward_audit_outcomes("
        "action, pool_address, trigger_ts, window_end_ts, status, success, "
        "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
        "holder_count, gold_dog_success, gold_dog_status, "
        "window_end_ts_6h, status_6h, success_6h, peak_market_cap_usd_6h, "
        "peak_market_cap_ts_6h, gain_pct_6h, evaluated_at_ts_6h, gold_dog_success_6h, gold_dog_status_6h"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "SHADOW_M5_120",
            "0xpool-shadow",
            1000,
            4600,
            "miss_100",
            0,
            10000.0,
            1000,
            0.0,
            5000,
            None,
            0,
            "price_miss",
            22600,
            "miss_100",
            0,
            10000.0,
            1000,
            0.0,
            23000,
            0,
            "price_miss",
        ),
    )
    store.db.commit()

    def fail_refresh(**_kwargs):
        raise AssertionError("settled outcomes should not be recalculated during summary")

    store.refresh_forward_audit_outcome = fail_refresh
    store.refresh_forward_audit_outcome_6h = fail_refresh

    summary = store.summarize_forward_audits(current_ts=30000)

    assert summary["total_alerts"] == 1
    assert summary["miss_alerts"] == 1
    assert summary["six_hour"]["miss_alerts"] == 1
