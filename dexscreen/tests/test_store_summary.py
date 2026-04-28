from dexscreen.store import DexscreenStore


def test_store_summarize_alert_outcomes_refreshes_and_groups_results(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")

    def insert(pool: str, ts: int, market_cap: float) -> None:
        store.insert_snapshot(
            pool_address=pool,
            ts=ts,
            token_address=f"{pool}token",
            symbol="AAA",
            token_name="Alpha",
            price_usd=1.0,
            market_cap_usd=market_cap,
            fdv_usd=market_cap,
            liquidity_usd=10_000.0,
            volume_m5_usd=2_000.0,
            volume_h1_usd=5_000.0,
            price_change_m5_pct=20.0,
            price_change_h1_pct=30.0,
            tx_buys_m5=3,
            tx_sells_m5=1,
            normalized_total_supply=100_000.0,
            raw={},
        )

    store.record_alert(
        detector="dex_mover_1m",
        pool_address="0xpool-hit",
        token_address="0xtoken-hit",
        trigger_ts=1000,
        market_cap_usd=15_000.0,
        payload={"symbol": "HIT", "kols": 5, "one_minute_diff_pct": 55.0, "m5_change_pct": 24.0},
    )
    insert("0xpool-hit", 1000, 15_000.0)
    insert("0xpool-hit", 1300, 31_000.0)

    store.record_alert(
        detector="dex_ignition",
        pool_address="0xpool-miss",
        token_address="0xtoken-miss",
        trigger_ts=2000,
        market_cap_usd=60_000.0,
        payload={"symbol": "MISS", "kols": 1, "one_minute_diff_pct": 32.0, "m5_change_pct": 42.0},
    )
    insert("0xpool-miss", 2000, 60_000.0)
    insert("0xpool-miss", 5300, 90_000.0)

    store.record_alert(
        detector="dex_mover_1m",
        pool_address="0xpool-pending",
        token_address="0xtoken-pending",
        trigger_ts=5000,
        market_cap_usd=120_000.0,
        payload={"symbol": "WAIT", "kols": 0, "one_minute_diff_pct": 120.0, "m5_change_pct": 66.0},
    )
    insert("0xpool-pending", 5000, 120_000.0)
    insert("0xpool-pending", 5200, 150_000.0)

    summary = store.summarize_alert_outcomes(current_ts=6000)

    assert summary["total_alerts"] == 3
    assert summary["completed_alerts"] == 2
    assert summary["pending_alerts"] == 1
    assert summary["hit_alerts"] == 1
    assert summary["miss_alerts"] == 1
    assert summary["hit_rate_pct"] == 50.0

    assert summary["by_detector"]["dex_mover_1m"]["total_alerts"] == 2
    assert summary["by_detector"]["dex_mover_1m"]["completed_alerts"] == 1
    assert summary["by_detector"]["dex_mover_1m"]["pending_alerts"] == 1
    assert summary["by_detector"]["dex_mover_1m"]["hit_alerts"] == 1
    assert summary["by_detector"]["dex_mover_1m"]["hit_rate_pct"] == 100.0
    assert summary["by_detector"]["dex_ignition"]["miss_alerts"] == 1

    assert summary["by_market_cap_bucket"]["lt_20k"]["hit_alerts"] == 1
    assert summary["by_market_cap_bucket"]["50k_to_100k"]["miss_alerts"] == 1
    assert summary["by_market_cap_bucket"]["100k_to_250k"]["pending_alerts"] == 1

    assert summary["by_kol_bucket"]["3_to_5"]["hit_alerts"] == 1
    assert summary["by_kol_bucket"]["1_to_2"]["miss_alerts"] == 1
    assert summary["by_kol_bucket"]["0"]["pending_alerts"] == 1
    assert summary["by_one_minute_diff_bucket"]["50_to_100"]["hit_alerts"] == 1
    assert summary["by_one_minute_diff_bucket"]["20_to_50"]["miss_alerts"] == 1
    assert summary["by_one_minute_diff_bucket"]["100_plus"]["pending_alerts"] == 1
    assert summary["by_m5_change_bucket"]["15_to_30"]["hit_alerts"] == 1
    assert summary["by_m5_change_bucket"]["30_to_60"]["miss_alerts"] == 1
    assert summary["by_m5_change_bucket"]["60_plus"]["pending_alerts"] == 1
    assert summary["threshold_suggestions"]["one_minute_diff_pct_min"]["value"] == 50.0
    assert summary["threshold_suggestions"]["one_minute_diff_pct_min"]["bucket"] == "50_to_100"
    assert summary["threshold_suggestions"]["m5_change_pct_min"]["value"] == 15.0
    assert summary["threshold_suggestions"]["kols_min"]["value"] == 3
    assert summary["threshold_suggestions"]["market_cap_max_usd"]["value"] == 20_000.0
