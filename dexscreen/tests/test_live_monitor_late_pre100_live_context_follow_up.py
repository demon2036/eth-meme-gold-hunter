from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_late_pre100_live_context_follow_up_promotes_gm_shape(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x74f908835b8fcc74ce720fa5e6857a41a373fbea"
    pair = "0x8f5ca9d6cff87eb3984770d4ae50f4ceae00e37a"
    store.insert_snapshot(
        pool_address=pair,
        ts=1_000,
        token_address=token,
        symbol="GM",
        token_name="GM",
        price_usd=1.0,
        market_cap_usd=43_739.0,
        fdv_usd=43_739.0,
        liquidity_usd=23_297.66,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=17.3,
        price_change_h1_pct=65.91,
        price_change_h6_pct=81.1,
        tx_buys_m5=6,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 171, "source": "live_board"},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "GM",
                "name": "GM",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 59_566.0,
                "liquidity_usd": 27_401.73,
                "m5_change_pct": 0.0,
                "h1_change_pct": -9.18,
                "h6_change_pct": 148.0,
                "m5_buys": 0,
                "holder_count": 179,
            }
        ],
        store=store,
        current_ts=1_120,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP" in row["report_gate_hits"]
    assert row["late_pre100_live_context_follow_up_reason"] == "late_gold_watch_with_pre100_live_context_still_tradeable"
    assert row["late_pre100_reference_ts"] == 1_000
    assert row["late_pre100_reference_mc"] == 43_739.0
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["late_pre100_reference_ts"] == 1_000
    assert alert["payload"]["late_pre100_reference_mc"] == 43_739.0


def test_late_pre100_live_context_follow_up_promotes_rog_shape(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x01261fd1efac26f4f054880dbe00f4c223eb45bb"
    pair = "0xd06242dbc65ed9a21490598eec763a6dd04d8274"
    store.insert_snapshot(
        pool_address=pair,
        ts=1_000,
        token_address=token,
        symbol="ROG",
        token_name="ROG",
        price_usd=1.0,
        market_cap_usd=8_721.0,
        fdv_usd=8_721.0,
        liquidity_usd=8_739.72,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=88.11,
        price_change_h1_pct=88.11,
        price_change_h6_pct=82.51,
        tx_buys_m5=10,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 261, "source": "live_board"},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "ROG",
                "name": "ROG",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h1", "dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 9_589.0,
                "liquidity_usd": 9_164.35,
                "m5_change_pct": 10.23,
                "h1_change_pct": 107.0,
                "h6_change_pct": 101.0,
                "m5_buys": 4,
                "holder_count": 261,
            }
        ],
        store=store,
        current_ts=1_120,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"


def test_late_pre100_live_context_follow_up_does_not_promote_when_current_mc_too_far_from_reference(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x74f908835b8fcc74ce720fa5e6857a41a373fbea"
    pair = "0x8f5ca9d6cff87eb3984770d4ae50f4ceae00e37a"
    store.insert_snapshot(
        pool_address=pair,
        ts=1_000,
        token_address=token,
        symbol="GM",
        token_name="GM",
        price_usd=1.0,
        market_cap_usd=43_739.0,
        fdv_usd=43_739.0,
        liquidity_usd=23_297.66,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=17.3,
        price_change_h1_pct=65.91,
        price_change_h6_pct=81.1,
        tx_buys_m5=6,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 171, "source": "live_board"},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "GM",
                "name": "GM",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 153_264.0,
                "liquidity_usd": 43_312.92,
                "m5_change_pct": 0.0,
                "h1_change_pct": 0.64,
                "h6_change_pct": 46.93,
                "m5_buys": 0,
                "holder_count": 212,
            }
        ],
        store=store,
        current_ts=1_400,
    )

    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert "LATE_PRE100_LIVE_CONTEXT_FOLLOW_UP" not in (row.get("report_gate_hits") or [])
    assert store.get_latest_alert(pool_address=pair) is None
