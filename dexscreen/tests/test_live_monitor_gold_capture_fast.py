from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_late_gold_watch_requires_holder_count_above_100() -> None:
    row = {
        "symbol": "LOWHOLD",
        "token_address": "0xlowhold",
        "debot_url": "https://app.debot.ai/token/eth/0xlowhold",
        "market_cap_usd": 160_000,
        "liquidity_usd": 30_000,
        "m5_change_pct": 180.0,
        "h1_change_pct": 240.0,
        "h6_change_pct": 300.0,
        "holder_count": 100,
        "alert_action": "",
        "report_gate_source": "dex_ignition",
        "report_gate_hits": ["dex_ignition"],
    }

    assert build_late_gold_watch_alerts([row]) == []

def test_gold_like_unalerted_ignores_existing_enter_100_alert() -> None:
    row = {
        "symbol": "UAP",
        "token_address": "0xuap",
        "debot_url": "https://app.debot.ai/token/eth/0xuap",
        "market_cap_usd": 23_644,
        "liquidity_usd": 14_059.44,
        "m5_change_pct": 138.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 53,
        "holder_count": 163,
        "token_has_enter_100_alert": True,
        "token_enter_100_market_cap_usd": 9_530.0,
        "report_gate_source": "LATE_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "LATE_GOLD_WATCH"],
    }

    assert build_gold_like_unalerted([row]) == []

def test_gold_like_unalerted_keeps_existing_late_gold_watch_without_enter_100_alert() -> None:
    row = {
        "symbol": "MarsDoge",
        "token_address": "0xmarsdoge",
        "debot_url": "https://app.debot.ai/token/eth/0xmarsdoge",
        "market_cap_usd": 11_385,
        "liquidity_usd": 5_332.02,
        "m5_change_pct": 178.0,
        "h1_change_pct": 178.0,
        "h6_change_pct": 178.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 16,
        "holder_count": 549,
        "alert_action": "LATE_GOLD_WATCH",
        "report_gate_source": "LATE_GOLD_WATCH",
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "LATE_GOLD_WATCH"],
        "alert_eligible": True,
    }

    assert build_gold_like_unalerted([row]) == [
        {
            "symbol": "MarsDoge",
            "token_address": "0xmarsdoge",
            "debot_url": "https://app.debot.ai/token/eth/0xmarsdoge",
            "market_cap_usd": 11_385.0,
            "liquidity_usd": 5_332.02,
            "m5_change_pct": 178.0,
            "one_minute_diff_pct": 0.0,
            "m5_buys": 16,
            "holder_count": 549,
            "report_gate_source": "LATE_GOLD_WATCH",
            "report_gate_hits": ["dex_ignition", "dex_rank_m5", "LATE_GOLD_WATCH"],
            "enter_100_blockers": ["already_reached_100pct_change"],
        }
    ]

def test_late_gold_watch_exposes_100k_holder_candidate_without_enter_100() -> None:
    row = {
        "symbol": "MISSLATE",
        "token_address": "0xmisslate",
        "debot_url": "https://app.debot.ai/token/eth/0xmisslate",
        "market_cap_usd": 140_000,
        "liquidity_usd": 25_000,
        "m5_change_pct": 45.0,
        "h1_change_pct": 130.0,
        "h6_change_pct": 260.0,
        "one_minute_diff_pct": 8.0,
        "m5_buys": 6,
        "holder_count": 180,
        "alert_action": "",
        "report_gate_source": "dex_ignition",
        "report_gate_hits": ["dex_ignition"],
        "enter_100_blockers": ["market_cap_usd_gt_12000"],
    }

    assert build_late_gold_watch_alerts([row]) == [
        {
            "severity": "severe",
            "reason": "holder_gt_100_market_cap_gte_100k_without_enter_100",
            "symbol": "MISSLATE",
            "token_address": "0xmisslate",
            "debot_url": "https://app.debot.ai/token/eth/0xmisslate",
            "market_cap_usd": 140_000.0,
            "liquidity_usd": 25_000.0,
            "m5_change_pct": 45.0,
            "h1_change_pct": 130.0,
            "h6_change_pct": 260.0,
            "one_minute_diff_pct": 8.0,
            "m5_buys": 6,
            "holder_count": 180,
            "report_gate_source": "dex_ignition",
            "report_gate_hits": ["dex_ignition"],
            "enter_100_blockers": [
                "already_reached_100pct_change",
                "market_cap_usd_gt_12000",
                "one_minute_diff_pct_lt_50",
                "m5_change_pct_lt_60",
            ],
            "alert_market_cap_usd": 0.0,
            "alert_detector": "",
        }
    ]

def test_row_passes_precision_capture_ignition_gate_accepts_low_mc_buy_pressure_lane() -> None:
    assert row_passes_precision_capture_ignition_gate(
        {
            "market_cap_usd": 10_250,
            "liquidity_usd": 9_700,
            "m5_change_pct": 19.87,
            "one_minute_diff_pct": 0.0,
            "m5_buys": 13,
            "kols": 0,
        }
    ) is True

def test_merge_candidate_rows_marks_capture_ignition_rows_alert_eligible() -> None:
    token = "0x5858585858585858585858585858585858585858"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair",
                    "symbol": "CATCH",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 10_250,
                    "liquidity_usd": 9_700,
                    "m5_change_pct": 19.87,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 13,
                    "kols": 0,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["report_eligible"] is True
    assert row["alert_eligible"] is True
    assert row["report_gate_source"] == "dex_ignition_precision_capture"
    assert row["report_gate_hits"] == ["dex_ignition", "dex_ignition_precision_capture"]

def test_merge_candidate_rows_keeps_precision_priority_over_capture_lane() -> None:
    token = "0x5959595959595959595959595959595959595959"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair",
                    "symbol": "STRICT1M",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 10_500,
                    "liquidity_usd": 10_200,
                    "m5_change_pct": 22.0,
                    "one_minute_diff_pct": 35.0,
                    "m5_buys": 8,
                    "kols": 0,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["alert_eligible"] is True
    assert row["report_gate_source"] == "dex_ignition_precision"
    assert row["report_gate_hits"] == ["dex_ignition", "dex_ignition_precision"]

def test_merge_candidate_rows_marks_fast_mover_rows_report_eligible() -> None:
    mover_token = "0x7777777777777777777777777777777777777777"

    board = merge_candidate_rows(
        promo={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": []},
        ignition={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": []},
        movers={
            "generated_at": 1777032000,
            "movers": [
                {
                    "token_address": mover_token,
                    "symbol": "FAST",
                    "pool_address": "0xpool",
                    "one_minute_diff_pct": 24.5,
                    "m5_change_pct": 18.0,
                    "tx_buys_m5": 3,
                    "market_cap_usd": 120_000,
                    "liquidity_usd": 18_000,
                    "kols": 4,
                    "kol_hold_count": 1,
                    "smart_wallet_count": 0,
                }
            ],
        },
    )

    assert len(board) == 1
    row = board[0]
    assert row["report_eligible"] is True
    assert row["report_gate_source"] == "dex_mover_1m"
    assert row["report_gate_hits"] == ["dex_mover_1m"]
    assert row["latest_event_type"] == "mover"
    assert row["report_gate"]["observed_one_minute_diff_pct"] == 24.5
    assert row["report_gate"]["observed_m5_change_pct"] == 18.0
    assert row["report_gate"]["observed_m5_buys"] == 3
    assert row["report_gate"]["observed_kols"] == 4

def test_merge_candidate_rows_rejects_fast_mover_without_5m_confirmation() -> None:
    mover_token = "0x7878787878787878787878787878787878787878"

    board = merge_candidate_rows(
        promo={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": []},
        ignition={"scanned_at_utc": "2026-04-24T12:00:00+00:00", "matches": []},
        movers={
            "generated_at": 1777032000,
            "movers": [
                {
                    "token_address": mover_token,
                    "symbol": "NO5M",
                    "pool_address": "0xpool-no5m",
                    "one_minute_diff_pct": 52.0,
                    "m5_change_pct": 8.0,
                    "tx_buys_m5": 1,
                    "market_cap_usd": 90_000,
                    "liquidity_usd": 18_000,
                    "kols": 5,
                    "kol_hold_count": 2,
                    "smart_wallet_count": 1,
                }
            ],
        },
    )

    assert len(board) == 1
    row = board[0]
    assert row["report_eligible"] is False
    assert row["report_gate_hits"] == []

def test_merge_candidate_rows_keeps_secondary_fast_mover_gate_hits_for_ignition_rows() -> None:
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": IGNITION_TOKEN,
                    "symbol": "FIRE",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 50_000,
                    "liquidity_usd": 12_000,
                    "kols": 1,
                    "kol_hold_count": 1,
                }
            ],
        },
        movers={
            "generated_at": 1777032000,
            "movers": [
                {
                    "token_address": IGNITION_TOKEN,
                    "symbol": "FIRE",
                    "pool_address": "0xpool",
                    "one_minute_diff_pct": 28.5,
                    "m5_change_pct": 20.0,
                    "tx_buys_m5": 4,
                    "market_cap_usd": 50_000,
                    "liquidity_usd": 18_000,
                    "kols": 4,
                    "kol_hold_count": 1,
                    "smart_wallet_count": 0,
                }
            ],
        },
    )

    row = board[0]
    assert row["report_gate_source"] == "dex_ignition"
    assert row["report_gate_hits"] == ["dex_ignition", "dex_mover_1m"]
    assert row["report_gate"] == {"price_change_m5_gt": 15.0}

def test_merge_candidate_rows_preserves_wallet_priority_fields() -> None:
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": IGNITION_TOKEN,
                    "symbol": "FIRE",
                    "report_eligible": True,
                    "kols": 4,
                    "kol_hold_count": 1,
                    "smart_wallet_count": 7,
                    "report_priority_score": 7,
                }
            ],
        },
        movers={
            "generated_at": 1777032000,
            "movers": [
                {
                    "token_address": IGNITION_TOKEN,
                    "symbol": "FIRE",
                    "kols": 9,
                    "kol_hold_count": 2,
                    "smart_wallet_count": 3,
                    "report_priority_score": 9,
                }
            ],
        },
    )

    assert len(board) == 1
    row = board[0]
    assert row["kols"] == 9
    assert row["kol_hold_count"] == 2
    assert row["smart_wallet_count"] == 7
    assert row["report_priority_score"] == 9
