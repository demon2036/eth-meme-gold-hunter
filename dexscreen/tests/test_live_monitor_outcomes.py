from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_report_priority_tuple_prioritizes_eligible_wallet_priority_then_dex_strength() -> None:
    eligible_low_wallet = {
        "token_address": PROMO_TOKEN,
        "report_eligible": True,
        "kols": 1,
        "smart_wallet_count": 0,
        "report_priority_score": 1,
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 100,
        "m5_change_pct": 16.0,
        "m5_buys": 2,
        "liquidity_usd": 5_000,
        "market_cap_usd": 10_000,
    }
    ineligible_high_wallet = {
        "token_address": IGNITION_TOKEN,
        "report_eligible": False,
        "kols": 99,
        "smart_wallet_count": 0,
        "report_priority_score": 99,
        "source_tags": ["promo"],
        "latest_event_ts_ms": 1000,
        "m5_change_pct": 99.0,
        "m5_buys": 20,
        "liquidity_usd": 100_000,
        "market_cap_usd": 1_000_000,
    }
    eligible_high_wallet = dict(eligible_low_wallet, kols=9, report_priority_score=9)
    eligible_fast_mover = dict(
        eligible_low_wallet,
        report_gate_source="dex_ignition",
        report_gate_hits=["dex_ignition", "dex_mover_1m"],
    )

    assert report_priority_tuple(eligible_low_wallet) < report_priority_tuple(ineligible_high_wallet)
    assert report_priority_tuple(eligible_fast_mover) < report_priority_tuple(eligible_low_wallet)
    assert report_priority_tuple(eligible_high_wallet) < report_priority_tuple(eligible_low_wallet)

def test_enrich_board_with_alert_outcomes_records_enter_100_alert_at_scan_time(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    common = {
        "pool_address": "0xpair-fire",
        "token_address": IGNITION_TOKEN,
        "symbol": "FIRE",
        "token_name": "Fire",
        "price_usd": 1.0,
        "fdv_usd": 100000.0,
        "liquidity_usd": 15000.0,
        "volume_m5_usd": 5000.0,
        "volume_h1_usd": 20000.0,
        "price_change_m5_pct": 20.0,
        "price_change_h1_pct": 35.0,
        "tx_buys_m5": 3,
        "tx_sells_m5": 1,
        "normalized_total_supply": 100000.0,
        "raw": {},
    }

    rows = [
        {
            "token_address": IGNITION_TOKEN,
            "pair_address": "0xpair-fire",
            "symbol": "FIRE",
            "report_eligible": True,
            "alert_eligible": True,
            "alert_action": "ENTER_100",
            "report_gate_source": "ENTER_100",
            "report_gate_hits": ["dex_ignition", "ENTER_100"],
            "source_tags": ["ignition", "movers"],
            "latest_event_ts_ms": 1_000_000,
            "market_cap_usd": 100000.0,
            "liquidity_usd": 15000.0,
            "one_minute_diff_pct": 55.0,
            "m5_change_pct": 80.0,
            "m5_buys": 8,
        }
    ]

    enriched = enrich_board_with_alert_outcomes(rows, store=store, current_ts=1300)

    assert len(enriched) == 1
    row = enriched[0]
    assert row["alert_market_cap_usd"] == 100000.0
    assert row["alert_trigger_ts"] == 1300
    assert row["alert_peak_market_cap_usd_1h"] == 100000.0
    assert row["alert_peak_market_cap_ts_1h"] == 1300
    assert row["alert_gain_pct_1h"] == 0.0
    assert row["alert_outcome_status_1h"] == "pending_1h"
    assert row["alert_outcome_success_1h"] is False
    assert row["alert_peak_market_cap_usd_6h"] == 100000.0
    assert row["alert_peak_market_cap_ts_6h"] == 1300
    assert row["alert_gain_pct_6h"] == 0.0
    assert row["alert_outcome_status_6h"] == "pending_6h"
    assert row["alert_outcome_success_6h"] is False

def test_enrich_board_with_alert_outcomes_does_not_record_old_broad_gate_as_formal_alert(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    rows = [
        {
            "token_address": IGNITION_TOKEN,
            "pair_address": "0xpair-old",
            "symbol": "OLD",
            "report_eligible": True,
            "alert_eligible": True,
            "report_gate_source": "dex_mover_1m",
            "report_gate_hits": ["dex_mover_1m"],
            "source_tags": ["movers"],
            "latest_event_ts_ms": 1_000_000,
            "market_cap_usd": 100000.0,
            "liquidity_usd": 15000.0,
            "one_minute_diff_pct": 55.0,
            "m5_change_pct": 20.0,
            "m5_buys": 8,
        }
    ]

    enriched = enrich_board_with_alert_outcomes(rows, store=store, current_ts=1300)

    assert enriched[0].get("alert_trigger_ts") is None
    assert store.summarize_alert_outcomes(current_ts=1300)["total_alerts"] == 0

def test_goal_md_watch_actions_are_forward_audit_only_not_stored_formal_alerts(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    row = {
        "token_address": IGNITION_TOKEN,
        "pair_address": "0xpair-preholder",
        "symbol": "WATCHONLY",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 1_200_000,
        "price_usd": 0.00042,
        "market_cap_usd": 42_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 160.0,
        "h1_change_pct": 170.0,
        "m5_buys": 8,
        "holder_count": 80,
        "forward_audit_action": "PRE_HOLDER_GOLD_WATCH",
        "forward_audit_reason": "pre_holder_strong_momentum_low_mc",
    }

    enriched = enrich_board_with_alert_outcomes([row], store=store, current_ts=1300)

    assert enriched[0]["forward_audit_action"] == "PRE_HOLDER_GOLD_WATCH"
    assert enriched[0].get("alert_trigger_ts") is None
    assert store.summarize_alert_outcomes(current_ts=1300)["total_alerts"] == 0
    assert store.summarize_forward_audits(current_ts=1300)["total_alerts"] == 1


def test_enrich_board_with_alert_outcomes_persists_strategy_provenance_on_alerts_and_audits(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    formal_row = {
        "token_address": IGNITION_TOKEN,
        "pair_address": "0xpair-formal-prov",
        "symbol": "FORMALPROV",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_ignition", "ENTER_100"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 1_200_000,
        "market_cap_usd": 44_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 140.0,
        "h1_change_pct": 170.0,
        "m5_buys": 8,
        "holder_count": 140,
    }
    watch_row = {
        "token_address": PROMO_TOKEN,
        "pair_address": "0xpair-watch-prov",
        "symbol": "WATCHPROV",
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_source": "PRE_HOLDER_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"],
        "source_tags": ["ignition"],
        "latest_event_ts_ms": 1_200_000,
        "market_cap_usd": 42_000.0,
        "liquidity_usd": 12_000.0,
        "m5_change_pct": 160.0,
        "h1_change_pct": 170.0,
        "m5_buys": 8,
        "holder_count": 80,
        "forward_audit_action": "PRE_HOLDER_GOLD_WATCH",
        "forward_audit_reason": "pre_holder_strong_momentum_low_mc",
    }

    enrich_board_with_alert_outcomes([formal_row, watch_row], store=store, current_ts=1300)

    alert = store.get_latest_alert_for_token(token_address=IGNITION_TOKEN, detector="ENTER_100")
    assert alert is not None
    alert_payload = alert["payload"]
    assert alert_payload["strategy_experiment_id"]
    assert alert_payload["strategy_branch"]
    assert alert_payload["adjudicator_mode"]
    assert alert_payload["decision_path"]
    assert alert_payload["candidate_class"]

    audit = store.get_latest_forward_audit(pool_address="0xpair-watch-prov", action="PRE_HOLDER_GOLD_WATCH")
    assert audit is not None
    audit_payload = audit["payload"]
    assert audit_payload["strategy_experiment_id"]
    assert audit_payload["strategy_branch"]
    assert audit_payload["adjudicator_mode"]
    assert audit_payload["decision_path"]
    assert audit_payload["candidate_class"]

def test_enrich_board_with_alert_outcomes_suppresses_late_watch_after_token_enter_100(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    store.record_alert(
        detector="ENTER_100",
        pool_address="0xpair-early",
        token_address=IGNITION_TOKEN,
        trigger_ts=1200,
        market_cap_usd=20_000.0,
        payload={"symbol": "ALREADY", "holder_count": 150},
    )
    rows = [
        {
            "token_address": IGNITION_TOKEN,
            "pair_address": "0xpair-late",
            "symbol": "ALREADY",
            "report_eligible": True,
            "alert_eligible": True,
            "alert_action": "LATE_GOLD_WATCH",
            "report_gate_source": "LATE_GOLD_WATCH",
            "report_gate_hits": ["dex_ignition", "LATE_GOLD_WATCH"],
            "source_tags": ["ignition"],
            "market_cap_usd": 120_000.0,
            "liquidity_usd": 20_000.0,
            "m5_change_pct": 30.0,
            "h1_change_pct": 140.0,
            "m5_buys": 0,
            "holder_count": 150,
        }
    ]

    enriched = enrich_board_with_alert_outcomes(rows, store=store, current_ts=1300)

    assert enriched[0]["token_has_enter_100_alert"] is True
    assert enriched[0]["alert_eligible"] is False
    assert enriched[0]["alert_action"] == ""
    assert build_late_gold_watch_alerts(enriched) == []

def test_enrich_board_with_alert_outcomes_persists_live_board_snapshot(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    rows = [
        {
            "token_address": IGNITION_TOKEN,
            "pair_address": "0xpair-live",
            "symbol": "LIVE",
            "name": "Live Token",
            "report_eligible": True,
            "alert_eligible": True,
            "report_gate_source": "ENTER_100",
            "report_gate_hits": ["dex_ignition", "ENTER_100"],
            "source_tags": ["ignition", "movers"],
            "latest_event_ts_ms": 1_000_000,
            "price_usd": 0.00012,
            "market_cap_usd": 12_000.0,
            "fdv_usd": 12_000.0,
            "liquidity_usd": 10_000.0,
            "volume_m5_usd": 1_500.0,
            "volume_h1_usd": 5_000.0,
            "m5_change_pct": 160.0,
            "h1_change_pct": 240.0,
            "h6_change_pct": 360.0,
            "m5_buys": 9,
            "m5_sells": 1,
            "holder_count": 101,
        }
    ]

    enrich_board_with_alert_outcomes(rows, store=store, current_ts=1200)

    snapshot = store.find_latest_snapshot_in_window(
        pool_address="0xpair-live",
        min_ts=1000,
        max_ts=1000,
    )
    assert snapshot is not None
    assert snapshot["token_address"] == IGNITION_TOKEN
    assert snapshot["market_cap_usd"] == 12_000.0
    assert snapshot["price_change_m5_pct"] == 160.0
    assert snapshot["price_change_h6_pct"] == 360.0
    assert snapshot["tx_buys_m5"] == 9
    assert json.loads(snapshot["raw_json"])["holder_count"] == 101
