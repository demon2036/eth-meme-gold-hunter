from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_pre_holder_follow_up_promotes_life_shape_to_formal_enter_100(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x039e9436a54481ed5caff14696a1dfa1f2c39bfe"
    pair = "0x75d012069ae815ac70fdb577748495f945a5f9da1ef21e2d6bb10abfcd982739"
    store.record_alert(
        detector="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=10_484.0,
        payload={"symbol": "LIFE", "holder_count": 34},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "LIFE",
                "name": "Curiosity & Adventure",
                "source_tags": ["board_rank", "ignition"],
                "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 211_027.0,
                "liquidity_usd": 82_603.83,
                "m5_change_pct": 18.51,
                "h1_change_pct": 26_704.0,
                "h6_change_pct": 26_704.0,
                "m5_buys": 264,
                "holder_count": 594,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 211_027.0
    assert alert["payload"]["pre_holder_trigger_ts"] == 1_000


def test_pre_holder_follow_up_promotes_confirmed_h6_without_current_m5_buys(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xc74f28e0b71743d43af329b5e0259fcfda91ba6e"
    pair = "0x0ff11d766a6fdf24348a513ae664868282923589"
    store.record_alert(
        detector="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=7_520.0,
        payload={"symbol": "HENRY", "holder_count": 23},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "HENRY",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 153_500.0,
                "liquidity_usd": 30_000.0,
                "m5_change_pct": 0.0,
                "h1_change_pct": -31.0,
                "h6_change_pct": 7_110.0,
                "m5_buys": 0,
                "holder_count": 2_013,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 153_500.0


def test_pre_holder_follow_up_promotes_from_forward_audit_without_pre_holder_alert_record(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x000006000c41e48317f2c2ff7f479d631ba8ed7f"
    pair = "0x96c22649807c3aa935a888d58e19d1541d6ba3c4"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=24_142.0,
        payload={"symbol": "WOH", "holder_count": 18},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "WOH",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 107_306.0,
                "liquidity_usd": 48_459.27,
                "m5_change_pct": 36.42,
                "h1_change_pct": 1_604.0,
                "h6_change_pct": 1_604.0,
                "m5_buys": 9,
                "holder_count": 109,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["pre_holder_trigger_ts"] == 1_000


def test_pre_holder_follow_up_uses_earliest_forward_audit_seed_when_rechecks_raise_pre_mc(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x000006000c41e48317f2c2ff7f479d631ba8ed7f"
    pair = "0x96c22649807c3aa935a888d58e19d1541d6ba3c4"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=24_142.0,
        payload={"symbol": "WOH", "holder_count": 18},
    )
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_100,
        market_cap_usd=69_648.0,
        payload={"symbol": "WOH", "holder_count": 61},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "WOH",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 107_306.0,
                "liquidity_usd": 48_459.27,
                "m5_change_pct": 36.42,
                "h1_change_pct": 1_604.0,
                "h6_change_pct": 1_604.0,
                "m5_buys": 9,
                "holder_count": 109,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["pre_holder_trigger_ts"] == 1_000
    assert alert["payload"]["pre_holder_market_cap_usd"] == 24_142.0


def test_pre_holder_follow_up_promotes_from_snapshot_without_current_board_row(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xd4c65c844d17ed43ceaac9a1936527aa43d64852"
    pair = "0x6f9ebf9c0e79c5c037d16200010d2c80b32781cc"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=14_171.0,
        payload={"symbol": "ALIENPEPE", "holder_count": 56},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_300,
        token_address=token,
        symbol="ALIENPEPE",
        token_name="Alien Pepe",
        price_usd=0.00001,
        market_cap_usd=75_824.0,
        fdv_usd=75_824.0,
        liquidity_usd=19_254.58,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=-11.79,
        price_change_h1_pct=24.54,
        price_change_h6_pct=6_005.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 126},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert len(rows) == 1
    [row] = rows
    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["source_tags"] == ["snapshot_follow_up"]
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 75_824.0
    assert alert["payload"]["pre_holder_trigger_ts"] == 1_000


def test_pre_holder_follow_up_promotes_strong_retrace_holder_confirmation_shape(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x12754cc0abec67fbc38f30012778cc91d43385d6"
    pair = "0xcca77add4789794d27c70bd80b7d2a436cb174b3"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=35_579.0,
        payload={"symbol": "E.T.", "holder_count": 50},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "E.T.",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 25_286.0,
                "liquidity_usd": 10_373.09,
                "m5_change_pct": 40.67,
                "h1_change_pct": -37.88,
                "h6_change_pct": 953.0,
                "m5_buys": 6,
                "holder_count": 147,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert "PRE_HOLDER_RETRACE_FOLLOW_UP" in row["report_gate_hits"]
    assert row["pre_holder_follow_up_reason"] == "pre_holder_retrace_holder_confirmed_continuation"
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["pre_holder_trigger_ts"] == 1_000


def test_pre_holder_follow_up_does_not_promote_retrace_shape_without_enough_buys(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x12754cc0abec67fbc38f30012778cc91d43385d6"
    pair = "0xcca77add4789794d27c70bd80b7d2a436cb174b3"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=35_579.0,
        payload={"symbol": "E.T.", "holder_count": 50},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "E.T.",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 25_286.0,
                "liquidity_usd": 10_373.09,
                "m5_change_pct": 40.67,
                "h1_change_pct": -37.88,
                "h6_change_pct": 953.0,
                "m5_buys": 5,
                "holder_count": 147,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert "PRE_HOLDER_RETRACE_FOLLOW_UP" not in row["report_gate_hits"]
    assert store.get_latest_alert(pool_address=pair) is None


def test_pre_holder_follow_up_promotes_holder_confirmation_just_above_250k_boundary(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x814bae70c5782f2a08b1893543fab49ceb77569f"
    pair = "0x176b50019468425f4dba65705358657b48166a01"
    store.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=15_974.0,
        payload={"symbol": "TOASTY", "holder_count": 36},
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "TOASTY",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 250_970.0,
                "liquidity_usd": 42_675.33,
                "m5_change_pct": 0.0,
                "h1_change_pct": 45.62,
                "h6_change_pct": 435.0,
                "m5_buys": 0,
                "holder_count": 101,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "PRE_HOLDER_FOLLOW_UP" in row["report_gate_hits"]
    assert row["pre_holder_follow_up_reason"] == "pre_holder_follow_up_holder_confirmed_still_tradeable"
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
