from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_row_passes_enter_100_gate_accepts_low_mc_holder_buy_pressure_without_social_lane() -> None:
    row = {
        "source_tags": ["board_rank", "ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1"],
        "market_cap_usd": 12_076,
        "liquidity_usd": 14_132.64,
        "m5_change_pct": 29.01,
        "h1_change_pct": 29.01,
        "h6_change_pct": 0.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 24,
        "holder_count": 365,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 12_000}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 15_001}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 24.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 19}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 9}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False

def test_row_passes_enter_100_gate_accepts_high_social_near_100_midcap_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 70_730,
        "liquidity_usd": 20_069.98,
        "m5_change_pct": 69.93,
        "h1_change_pct": 96.27,
        "h6_change_pct": 57.54,
        "one_minute_diff_pct": 4.97,
        "m5_buys": 9,
        "holder_count": 220,
        "kols": 14,
        "kol_hold_count": 6,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 100_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 89.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 59.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 7}) is False
    assert row_passes_enter_100_gate({**row, "kols": 5, "kol_hold_count": 2}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False

def test_row_passes_enter_100_gate_accepts_usa_like_low_midcap_h1_buy_pressure_lane() -> None:
    row = {
        "source_tags": ["board_rank", "ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_h1"],
        "market_cap_usd": 15_729,
        "liquidity_usd": 15_193.95,
        "m5_change_pct": 12.69,
        "h1_change_pct": 96.81,
        "h6_change_pct": 0.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 9,
        "holder_count": 1_054,
        "kols": 1,
        "kol_hold_count": 1,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 20_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 94.99}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 8}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False

def test_row_passes_enter_100_gate_accepts_low_mc_early_m5_holder_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_m5"],
        "market_cap_usd": 7_657,
        "liquidity_usd": 14_266,
        "m5_change_pct": 47.97,
        "h1_change_pct": 47.97,
        "h6_change_pct": 0,
        "one_minute_diff_pct": 0,
        "m5_buys": 5,
        "holder_count": 230,
        "kols": 1,
    }

    assert row_passes_enter_100_gate(row) is True
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 44.99}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 8_001}) is False
    assert row_passes_enter_100_gate({**row, "kols": 0}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100}) is False

def test_row_passes_enter_100_gate_accepts_confirmed_low_mc_h1_holder_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1"],
        "market_cap_usd": 4_509,
        "liquidity_usd": 6_490.15,
        "m5_change_pct": 75.62,
        "h1_change_pct": 93.54,
        "h6_change_pct": 93.6,
        "one_minute_diff_pct": 20.0,
        "m5_buys": 5,
        "holder_count": 111,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "one_minute_diff_pct": 19.99}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 10_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 69.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 2}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 100.0}) is False

def test_row_passes_enter_100_gate_rejects_h1_lane_after_100pct() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 93_004,
        "liquidity_usd": 19_717.26,
        "m5_change_pct": 8.05,
        "h1_change_pct": 2926.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 35,
        "holder_count": 480,
    }

    assert row_passes_enter_100_gate(row) is False
    assert "already_reached_100pct_change" in enter_100_blockers(row)
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 100_001}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 99.99}) is False

def test_row_passes_enter_100_gate_rejects_live_h1_lane_with_four_m5_buys_after_100pct() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 33_669,
        "liquidity_usd": 13_089.59,
        "m5_change_pct": 24.79,
        "h1_change_pct": 141.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 4,
        "holder_count": 220,
    }

    assert row_passes_enter_100_gate(row) is False
    assert "already_reached_100pct_change" in enter_100_blockers(row)
    assert row_passes_enter_100_gate({**row, "m5_buys": 3}) is False

def test_row_passes_enter_100_gate_rejects_h6_lane_after_100pct() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 29_900,
        "liquidity_usd": 12_500.0,
        "m5_change_pct": 38.08,
        "h1_change_pct": 61.26,
        "h6_change_pct": 180.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 4,
        "holder_count": 461,
    }

    assert row_passes_enter_100_gate(row) is False
    assert "already_reached_100pct_change" in enter_100_blockers(row)
    assert row_passes_enter_100_gate({**row, "m5_buys": 3}) is False
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 99.99}) is False


def test_row_passes_enter_100_gate_accepts_high_confidence_h6_continuation_after_100pct() -> None:
    row = {
        "source_tags": ["board_rank"],
        "report_gate_hits": ["dex_rank_h6"],
        "market_cap_usd": 153_500,
        "liquidity_usd": 30_000,
        "m5_change_pct": 0.0,
        "h1_change_pct": -31.0,
        "h6_change_pct": 7_110.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 0,
        "holder_count": 2_013,
        "kols": 0,
        "kol_hold_count": 0,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 250_001}) is False
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 299.99}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False


def test_row_passes_enter_100_gate_accepts_holder_confirmed_sub100k_h1_bridge_lane() -> None:
    row = {
        "source_tags": ["board_rank", "promo"],
        "report_gate_hits": ["dex_rank_m5", "dex_rank_h1"],
        "market_cap_usd": 73_997,
        "liquidity_usd": 26_594.38,
        "m5_change_pct": 60.59,
        "h1_change_pct": 154.0,
        "h6_change_pct": 154.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 11,
        "holder_count": 114,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 39_999}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 100_000}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 99.99, "h6_change_pct": 99.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 7}) is False
    assert row_passes_enter_100_gate({**row, "liquidity_usd": 14_999.99}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 100}) is False


def test_row_passes_enter_100_gate_accepts_holder_confirmed_sub100k_h6_bridge_lane() -> None:
    row = {
        "source_tags": ["board_rank", "ignition"],
        "report_gate_hits": ["dex_ignition", "dex_rank_h1"],
        "market_cap_usd": 58_093,
        "liquidity_usd": 17_557.25,
        "m5_change_pct": 28.32,
        "h1_change_pct": 83.04,
        "h6_change_pct": 107.0,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 14,
        "holder_count": 201,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 99.99}) is False
    assert row_passes_enter_100_gate({**row, "report_gate_hits": ["dex_ignition"]}) is False


def test_row_passes_enter_100_gate_accepts_ignition_only_holder_ready_sub100k_h6_bridge_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 95_226.0,
        "liquidity_usd": 13_548.87,
        "m5_change_pct": 50.78,
        "h1_change_pct": 50.78,
        "h6_change_pct": 50.78,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 5,
        "holder_count": 4_672,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "report_gate_hits": ["dex_ignition", "dex_rank_h1"]}) is False
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 49.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 49.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 4}) is False
    assert row_passes_enter_100_gate({**row, "liquidity_usd": 12_999.99}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 149}) is False


def test_row_passes_enter_100_gate_accepts_ignition_only_slow_h6_continuation_bridge_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 97_873.0,
        "liquidity_usd": 33_611.62,
        "m5_change_pct": 16.13,
        "h1_change_pct": 27.66,
        "h6_change_pct": 83.97,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 7,
        "holder_count": 799,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "report_gate_hits": ["dex_ignition", "dex_rank_h1"]}) is False
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 79.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 40.01}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 6}) is False
    assert row_passes_enter_100_gate({**row, "liquidity_usd": 29_999.99}) is False
    assert row_passes_enter_100_gate({**row, "holder_count": 699}) is False


def test_row_passes_enter_100_gate_accepts_ignition_only_low_midcap_slow_h6_bridge_lane() -> None:
    row = {
        "source_tags": ["ignition"],
        "report_gate_hits": ["dex_ignition"],
        "market_cap_usd": 43_739.0,
        "liquidity_usd": 20_414.96,
        "m5_change_pct": 17.3,
        "h1_change_pct": 65.91,
        "h6_change_pct": 81.1,
        "one_minute_diff_pct": 0.0,
        "m5_buys": 6,
        "holder_count": 171,
    }

    assert row_passes_enter_100_gate(row) is True
    assert enter_100_blockers(row) == []
    assert row_passes_enter_100_gate({**row, "report_gate_hits": ["dex_ignition", "dex_rank_h1"]}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 29_999.99}) is False
    assert row_passes_enter_100_gate({**row, "market_cap_usd": 50_000.0}) is False
    assert row_passes_enter_100_gate({**row, "h1_change_pct": 64.99}) is False
    assert row_passes_enter_100_gate({**row, "h6_change_pct": 79.99}) is False
    assert row_passes_enter_100_gate({**row, "m5_change_pct": 20.01}) is False
    assert row_passes_enter_100_gate({**row, "m5_buys": 5}) is False
    assert row_passes_enter_100_gate({**row, "liquidity_usd": 19_999.99}) is False
