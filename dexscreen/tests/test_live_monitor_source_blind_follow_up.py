from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_merge_candidate_rows_marks_movers_only_holder_ready_row_for_source_blind_follow_up() -> None:
    token = "0x6e77a5582d66c7508ee55d87a35fc58efd552cf3"
    pair = "0x9a4fef41b106f971e83e967d51a5bcea91d39443"

    [row] = merge_candidate_rows(
        promo={"matches": [], "scanned_at_utc": "2026-04-27T01:58:28+00:00"},
        ignition={"matches": [], "scanned_at_utc": "2026-04-27T01:58:28+00:00"},
        board_rankings={"matches": [], "scanned_at_utc": "2026-04-27T01:58:28+00:00"},
        movers={
            "generated_at": 1_100,
            "movers": [
                {
                    "token_address": token,
                    "pool_address": pair,
                    "symbol": "CHARIZARD",
                    "token_name": "Charizard",
                    "market_cap_usd": 39_789.0,
                    "liquidity_usd": 30_397.94,
                    "m5_change_pct": 0.0,
                    "h1_change_pct": 0.0,
                    "h6_change_pct": 0.0,
                    "tx_buys_m5": 1,
                    "holder_count": 428,
                    "price_usd": 0.0001,
                    "debot_url": f"https://app.debot.ai/token/eth/{token}",
                }
            ],
        },
    )

    assert row["primary_source"] == "movers"
    assert row["report_gate_hits"] == []
    assert row["forward_audit_action"] == "SOURCE_BLIND_GOLD_WATCH"
    assert row["forward_audit_reason"] == "source_blind_movers_or_promo_seed"


def test_source_blind_follow_up_promotes_sub100k_snapshot_without_current_board_row(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x6e77a5582d66c7508ee55d87a35fc58efd552cf3"
    pair = "0x9a4fef41b106f971e83e967d51a5bcea91d39443"
    store.record_forward_audit(
        action="SOURCE_BLIND_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=39_789.0,
        payload={"symbol": "CHARIZARD", "source": "movers"},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_300,
        token_address=token,
        symbol="CHARIZARD",
        token_name="Charizard",
        price_usd=0.0001,
        market_cap_usd=86_309.0,
        fdv_usd=86_309.0,
        liquidity_usd=44_819.28,
        volume_m5_usd=4_000.0,
        volume_h1_usd=12_000.0,
        price_change_m5_pct=117.0,
        price_change_h1_pct=163.0,
        price_change_h6_pct=163.0,
        tx_buys_m5=26,
        tx_sells_m5=2,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 450},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert len(rows) == 1
    [row] = rows
    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["source_tags"] == ["snapshot_source_blind_follow_up"]
    assert "SOURCE_BLIND_SNAPSHOT_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["source_blind_trigger_ts"] == 1_000
    assert alert["market_cap_usd"] == 86_309.0


def test_source_blind_follow_up_promotes_100k_continuation_snapshot_without_current_board_row(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x7a0281b547c2f17c7408106a912338f54f636d69"
    pair = "0x88a84a18897d7977c73565731ecdfdba4ad5f990"
    store.record_forward_audit(
        action="SOURCE_BLIND_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=22_449.0,
        payload={"symbol": "MEME", "source": "movers"},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_300,
        token_address=token,
        symbol="MEME",
        token_name="MEME",
        price_usd=0.0001,
        market_cap_usd=122_559.0,
        fdv_usd=122_559.0,
        liquidity_usd=79_323.28,
        volume_m5_usd=1_000.0,
        volume_h1_usd=12_000.0,
        price_change_m5_pct=-3.07,
        price_change_h1_pct=15.47,
        price_change_h6_pct=512.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 229},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert len(rows) == 1
    [row] = rows
    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert "SOURCE_BLIND_SNAPSHOT_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 122_559.0


def test_source_blind_follow_up_promotes_quiet_sub100k_h6_continuation_snapshot(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xd730b101790e90051ee2db099ac8ee2c160d210c"
    pair = "0x5c1ad4939c993a48f4c90e5bf468e8a6fa553861"
    store.record_forward_audit(
        action="SOURCE_BLIND_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=22_449.0,
        payload={"symbol": "UPEGSTR", "source": "movers"},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_300,
        token_address=token,
        symbol="UPEGSTR",
        token_name="UPEGSTR",
        price_usd=0.0001,
        market_cap_usd=48_388.0,
        fdv_usd=48_388.0,
        liquidity_usd=22_068.98,
        volume_m5_usd=1_000.0,
        volume_h1_usd=12_000.0,
        price_change_m5_pct=-11.61,
        price_change_h1_pct=-64.43,
        price_change_h6_pct=1_915.0,
        tx_buys_m5=4,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 192},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert len(rows) == 1
    [row] = rows
    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["source_tags"] == ["snapshot_source_blind_follow_up"]
    assert "SOURCE_BLIND_SNAPSHOT_FOLLOW_UP" in row["report_gate_hits"]
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["payload"]["source_blind_trigger_ts"] == 1_000
    assert alert["market_cap_usd"] == 48_388.0


def test_source_blind_follow_up_does_not_promote_quiet_sub100k_h6_when_holder_distribution_too_wide(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0x74525393589f2219057b604e28e5c533aa897af5"
    pair = "0x28e3f473feb10999a5a6f26986e2135d460676c4"
    store.record_forward_audit(
        action="SOURCE_BLIND_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=13_465.0,
        payload={"symbol": "NASDANQ", "source": "movers"},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_300,
        token_address=token,
        symbol="NASDANQ",
        token_name="NASDANQ",
        price_usd=0.0001,
        market_cap_usd=45_809.0,
        fdv_usd=45_809.0,
        liquidity_usd=20_549.66,
        volume_m5_usd=1_000.0,
        volume_h1_usd=12_000.0,
        price_change_m5_pct=-4.83,
        price_change_h1_pct=382.0,
        price_change_h6_pct=462.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 282},
    )

    rows = enrich_board_with_alert_outcomes([], store=store, current_ts=1_300)

    assert rows == []
    assert store.get_latest_alert(pool_address=pair) is None
