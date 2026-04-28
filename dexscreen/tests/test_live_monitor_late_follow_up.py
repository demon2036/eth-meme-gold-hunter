from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_late_follow_up_promotes_snapshot_without_current_board_row_when_seed_row_now_passes_enter_100(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xa2ed223d3b3cc5d3024803dc4a25681a7f5ea899"
    pair = "0x8a8878048a2bb146826932a2f666c773491a23fd"
    store.record_forward_audit(
        action="LATE_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_151,
        market_cap_usd=76_870.0,
        payload={
            "symbol": "AUDA",
            "reason": "holder_gt_100_change_gte_100pct_without_enter_100",
            "source_tags": ["board_rank", "ignition", "movers"],
            "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1", "LATE_GOLD_WATCH"],
            "one_minute_diff_pct": 0.0,
            "m5_change_pct": 84.69,
            "h1_change_pct": 113.0,
            "h6_change_pct": 71.21,
            "m5_buys": 11,
            "holder_count": 224,
        },
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_150,
        token_address=token,
        symbol="AUDA",
        token_name="Auda",
        price_usd=1.0,
        market_cap_usd=76_870.0,
        fdv_usd=76_870.0,
        liquidity_usd=20_069.98,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=84.69,
        price_change_h1_pct=113.0,
        price_change_h6_pct=71.21,
        tx_buys_m5=11,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 224},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert len(rows) == 1
    [row] = rows
    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["source_tags"] == ["snapshot_late_follow_up"]
    assert "LATE_SNAPSHOT_FOLLOW_UP" in row["report_gate_hits"]
    assert row["late_follow_up_reason"] == "late_forward_audit_snapshot_reentry"
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 76_870.0
    assert alert["payload"]["late_trigger_ts"] == 1_151
    assert alert["payload"]["late_seed_market_cap_usd"] == 76_870.0


def test_late_follow_up_does_not_promote_snapshot_when_seed_row_still_fails_enter_100(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x934fa222c6d1aa6495658acb156806c3db238a57"
    pair = "0x840a491ab9dbaa064494bd012b9272bd9e185e6ff4544eed7b7078285cde16eb"
    store.record_forward_audit(
        action="LATE_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_151,
        market_cap_usd=120_000.0,
        payload={
            "symbol": "PEPETIDE",
            "reason": "holder_gt_100_market_cap_gte_100k_without_enter_100",
            "source_tags": ["board_rank"],
            "report_gate_hits": ["dex_rank_m5", "LATE_GOLD_WATCH"],
            "one_minute_diff_pct": 0.0,
            "m5_change_pct": 14.48,
            "h1_change_pct": 31.37,
            "h6_change_pct": 65.6,
            "m5_buys": 1,
            "holder_count": 393,
        },
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_150,
        token_address=token,
        symbol="PEPETIDE",
        token_name="Pepe-132",
        price_usd=0.000247,
        market_cap_usd=120_000.0,
        fdv_usd=120_000.0,
        liquidity_usd=18_764.43,
        volume_m5_usd=179.83,
        volume_h1_usd=464.31,
        price_change_m5_pct=14.48,
        price_change_h1_pct=31.37,
        price_change_h6_pct=65.6,
        tx_buys_m5=1,
        tx_sells_m5=0,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 393},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert rows == []
    assert store.get_latest_alert(pool_address=pair) is None
