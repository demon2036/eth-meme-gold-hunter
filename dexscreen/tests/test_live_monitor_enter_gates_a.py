from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_goal_md_watch_actions_are_not_formal_alerts() -> None:
    base = {
        "report_eligible": True,
        "alert_eligible": True,
        "market_cap_usd": 42_000,
        "liquidity_usd": 12_000,
        "holder_count": 80,
        "m5_change_pct": 140,
        "m5_buys": 8,
    }

    for action in ("LATE_GOLD_WATCH", "PRE_HOLDER_GOLD_WATCH", "UNKNOWN_HOLDER_GOLD_WATCH"):
        assert (
            row_is_formal_alert_eligible(
                {
                    **base,
                    "alert_action": action,
                    "report_gate_source": action,
                    "report_gate_hits": ["dex_ignition", action],
                }
            )
            is False
        )

    assert (
        row_is_formal_alert_eligible(
            {
                **base,
                "alert_action": "ENTER_100",
                "report_gate_source": "ENTER_100",
                "report_gate_hits": ["dex_ignition", "ENTER_100"],
                "holder_count": 101,
            }
        )
        is True
    )

def test_row_passes_precision_ignition_gate_accepts_strong_one_minute_lane() -> None:
    assert row_passes_precision_ignition_gate(
        {
            "market_cap_usd": 11_000,
            "liquidity_usd": 12_000,
            "m5_change_pct": 40.0,
            "one_minute_diff_pct": 35.0,
            "m5_buys": 6,
            "kols": 0,
        }
    ) is True

def test_row_passes_enter_100_gate_requires_realtime_t0_fields() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 11_964,
        "liquidity_usd": 10_548.34,
        "m5_change_pct": 80.0,
        "one_minute_diff_pct": 81.239,
        "m5_buys": 10,
        "holder_count": 101,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_report_gate(row)["observed_one_minute_diff_pct"] == 81.239
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 49.99}) is True
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 49.99, "m5_change_pct": 69.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 100.0}) is False
    assert "already_reached_100pct_change" in enter_100_blockers({**row, "m5_change_pct": 100.0})
    assert row_passes_enter_100_gate({**row, "source_tags": ["movers"], "report_gate_hits": []}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({k: v for k, v in row.items() if k != "holder_count"}) is False

def test_row_passes_enter_100_gate_rejects_already_100pct_high_m5_holder_expansion() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition", "dex_mover_1m"],
        "market_cap_usd": 34_244,
        "liquidity_usd": 20_260.91,
        "m5_change_pct": 1059.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 149,
        "holder_count": 180,
    }

    assert row_passes_enter_100_gate(row) is False
    assert "already_reached_100pct_change" in enter_100_blockers(row)
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert "holder_count_lte_100" in enter_100_blockers({**row, "holder_count": 100})
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 100_001}) is False
    assert "market_cap_usd_gt_50000" in enter_100_blockers({**row, "market_cap_usd": 100_001})

def test_row_passes_enter_100_gate_rejects_unconfirmed_high_m5_midcap_live_miss() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 36_413,
        "liquidity_usd": 24_000,
        "m5_change_pct": 232.0,
        "one_minute_diff_pct": 24.74,
        "m5_buys": 29,
        "holder_count": 401,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is False
    assert "high_m5_midcap_confirmation_missing" in enter_100_blockers(row)
    assert "already_reached_100pct_change" in enter_100_blockers(row)
    assert row_passes_enter_100_gate({**row, "kols": 1}) is False
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 30.0}) is False
    assert row_passes_enter_100_gate({**row, "report_gate_hits": ["dex_ignition", "dex_mover_1m"]}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 19_999}) is False

def test_row_passes_enter_100_gate_accepts_pre100_m5_original_buy_floor() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 28_548,
        "liquidity_usd": 17_106.59,
        "m5_change_pct": 90.0,
        "one_minute_diff_pct": 42.29049277715502,
        "m5_buys": 18,
        "holder_count": 407,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []

def test_row_passes_enter_100_gate_accepts_pre_100k_holder_m5_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 99_937,
        "liquidity_usd": 31_241.73,
        "m5_change_pct": 73.04,
        "h1_change_pct": 36.69,
        "one_minute_diff_pct": 21.0,
        "m5_buys": 18,
        "holder_count": 234,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 19.99}) is False
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 0, "kols": 6}) is True
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 0, "kol_hold_count": 3}) is True
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 100_001}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 9}) is False

def test_row_passes_enter_100_gate_accepts_social_confirmed_pre100_m5_lane() -> None:
    row = {
        "source_tags": ["board_rank", "ignition", "movers"],
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1", "dex_mover_1m"],
        "market_cap_usd": 21_742,
        "liquidity_usd": 11_481.64,
        "m5_change_pct": 77.5,
        "h1_change_pct": 77.5,
        "h6_change_pct": 34.64,
        "one_minute_diff_pct": 35.38,
        "m5_buys": 8,
        "holder_count": 213,
        "kols": 6,
        "kol_hold_count": 3,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "m5_buys": 5}) is False
    assert row_passes_enter_100_gate({**row, "kols": 0, "kol_hold_count": 0, "report_gate_hits": ["dex_ignition", "dex_rank_m5"]}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 29.99}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False

def test_row_passes_enter_100_gate_accepts_strong_1m_near_low_mc_lane() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition", "dex_mover_1m"],
        "market_cap_usd": 12_302,
        "liquidity_usd": 11_226.89,
        "m5_change_pct": 69.57,
        "h1_change_pct": 69.57,
        "h6_change_pct": 69.57,
        "one_minute_diff_pct": 68.49,
        "m5_buys": 9,
        "holder_count": 2_686,
        "kols": 1,
        "kol_hold_count": 1,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 15_001}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 64.99}) is False
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 59.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 7}) is False
    assert row_passes_enter_100_gate({**row, "kol_hold_count": 0, "report_gate_hits": ["dex_ignition"]}) is False

def test_row_passes_enter_100_gate_accepts_pre100_h1_low_mc_lane() -> None:
    row = {
        "source_tags": ["board_rank"],
        "report_gate_hits": ["dex_rank_m5", "dex_rank_h1"],
        "market_cap_usd": 8_148,
        "liquidity_usd": 8_364.61,
        "m5_change_pct": 18.84,
        "h1_change_pct": 76.51,
        "h6_change_pct": 0.0,
        "one_minute_diff_pct": 20.0,
        "m5_buys": 3,
        "holder_count": 346,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 19.99}) is False
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 0, "kols": 6}) is True
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 10_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 69.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 2}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False

def test_row_passes_enter_100_gate_accepts_near_100_h1_midcap_lane() -> None:
    row = {
        "source_tags": ["ignition", "movers"],
        "report_gate_hits": ["dex_ignition", "dex_mover_1m"],
        "market_cap_usd": 31_139,
        "liquidity_usd": 15_206,
        "m5_change_pct": 70.08,
        "h1_change_pct": 99.4,
        "h6_change_pct": 0.0,
        "one_minute_diff_pct": 20.0,
        "m5_buys": 7,
        "holder_count": 129,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 19.99}) is False
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 0, "kol_hold_count": 3}) is True
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 50_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 69.99}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 29.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 5}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False

def test_row_passes_enter_100_gate_accepts_low_mc_social_buy_pressure_lane() -> None:
    row = {
        "source_tags": ["board_rank", "ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1"],
        "market_cap_usd": 12_076,
        "liquidity_usd": 16_978,
        "m5_change_pct": 29.01,
        "h1_change_pct": 29.01,
        "h6_change_pct": 0.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 24,
        "holder_count": 365,
        "kols": 1,
        "kol_hold_count": 1,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 15_001}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 24.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 19}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 9}) is False
    assert row_passes_enter_100_gate({**row, "kols": 0, "kol_hold_count": 0}) is True
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False
