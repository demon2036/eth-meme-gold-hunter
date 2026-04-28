from dexscreen.store import DexscreenStore


def test_store_refresh_alert_outcome_requires_more_than_100_holders_for_gold_dog(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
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
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool-low-holder",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "LOW", "holder_count": 100},
    )
    store.insert_snapshot(pool_address="0xpool-low-holder", ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(pool_address="0xpool-low-holder", ts=1300, market_cap_usd=250000.0, **common)

    low_holder = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool-low-holder",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert low_holder["success"] is True
    assert low_holder["holder_count"] == 100
    assert low_holder["gold_dog_success"] is False
    assert low_holder["gold_dog_status"] == "price_hit_holder_count_too_low"

    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool-gold",
        token_address="0xtoken",
        trigger_ts=2000,
        market_cap_usd=100000.0,
        payload={"symbol": "GOLD", "holder_count": 101},
    )
    store.insert_snapshot(pool_address="0xpool-gold", ts=2000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(pool_address="0xpool-gold", ts=2300, market_cap_usd=250000.0, **common)

    gold = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool-gold",
        trigger_ts=2000,
        current_ts=6000,
    )

    assert gold["success"] is True
    assert gold["holder_count"] == 101
    assert gold["gold_dog_success"] is True
    assert gold["gold_dog_status"] == "gold_dog_hit"

def test_store_refresh_alert_outcome_requires_100k_peak_for_gold_dog(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool-small-peak",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
        "price_usd": 1.0,
        "fdv_usd": 10_000.0,
        "liquidity_usd": 10_000.0,
        "volume_m5_usd": 1000.0,
        "volume_h1_usd": 5000.0,
        "price_change_m5_pct": 120.0,
        "price_change_h1_pct": 180.0,
        "tx_buys_m5": 8,
        "tx_sells_m5": 1,
        "normalized_total_supply": 10_000.0,
        "raw": {},
    }
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool-small-peak",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=10_000.0,
        payload={"symbol": "SMALL", "holder_count": 150},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=10_000.0, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=22_000.0, **common)

    outcome = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool-small-peak",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert outcome["success"] is True
    assert outcome["peak_market_cap_usd"] == 22_000.0
    assert outcome["holder_count"] == 150
    assert outcome["gold_dog_success"] is False
    assert outcome["gold_dog_status"] == "price_hit_peak_market_cap_below_100k"

def test_store_refresh_alert_outcome_does_not_count_unknown_holders_as_gold_dog(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool-unknown-holder",
        "token_address": "0xtoken",
        "symbol": "AAA",
        "token_name": "Alpha",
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
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool-unknown-holder",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "UNKNOWN"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=250000.0, **common)

    outcome = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool-unknown-holder",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert outcome["success"] is True
    assert outcome["holder_count"] is None
    assert outcome["gold_dog_success"] is False
    assert outcome["gold_dog_status"] == "price_hit_holder_count_unknown"

def test_store_refresh_alert_outcome_counts_holders_observed_after_alert(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpool-late-holder",
        "token_address": "0xtoken",
        "symbol": "LATEHOLDER",
        "token_name": "Late Holder",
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
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpool-late-holder",
        token_address="0xtoken",
        trigger_ts=1000,
        market_cap_usd=100000.0,
        payload={"symbol": "LATEHOLDER"},
    )
    store.insert_snapshot(ts=1000, market_cap_usd=100000.0, raw={}, **common)
    store.insert_snapshot(ts=1300, market_cap_usd=250000.0, raw={"holder_count": 137}, **common)

    outcome = store.refresh_alert_outcome(
        detector="ENTER_100",
        pool_address="0xpool-late-holder",
        trigger_ts=1000,
        current_ts=5000,
    )

    assert outcome["success"] is True
    assert outcome["holder_count"] == 137
    assert outcome["gold_dog_success"] is True
    assert outcome["gold_dog_status"] == "gold_dog_hit"
