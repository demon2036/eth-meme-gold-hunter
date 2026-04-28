from __future__ import annotations

from dexscreen.eth_board_store import EthBoardStore


def test_upsert_session_preserves_first_seen_and_reopens_only_after_finalize(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    first = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair1",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=12.0,
        market_cap_usd=20_000.0,
        fdv_usd=22_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.02,
        raw={"source": "board"},
    )
    again = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair2",
        timeframe="h1",
        observed_at_ts=1_060,
        board_rank=2,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=18.0,
        market_cap_usd=25_000.0,
        fdv_usd=27_000.0,
        liquidity_usd=9_000.0,
        price_usd=0.025,
        raw={"source": "board"},
    )

    assert again["session_id"] == first["session_id"]
    assert again["first_seen_at"] == 1_000

    store.finalize_session(session_id=int(first["session_id"]), finalized_at=8_000)
    reopened = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair3",
        timeframe="m5",
        observed_at_ts=9_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=22.0,
        market_cap_usd=30_000.0,
        fdv_usd=31_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.03,
        raw={"source": "board"},
    )

    assert reopened["session_id"] != first["session_id"]
    assert reopened["first_seen_at"] == 9_000


def test_first_cycle_snapshot_can_supply_session_baseline_market_cap(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair1",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=9.0,
        market_cap_usd=None,
        fdv_usd=40_000.0,
        liquidity_usd=7_000.0,
        price_usd=0.04,
        raw={"source": "board"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair1",
        tracked_at_ts=1_022,
        source_kind="token_primary_pair",
        market_cap_usd=21_000.0,
        fdv_usd=40_000.0,
        liquidity_usd=7_500.0,
        price_usd=0.041,
        volume_m5_usd=2_000.0,
        volume_h1_usd=6_000.0,
        price_change_m5_pct=10.0,
        price_change_h1_pct=15.0,
        raw={"source": "track"},
    )

    refreshed = store.get_session(int(session["session_id"]))

    assert refreshed["session_baseline_ts"] == 1_022
    assert refreshed["session_baseline_market_cap_usd"] == 21_000.0


def test_record_alert_outcome_hits_when_1h_peak_cap_and_gain_rule_pass(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=50_000.0,
        fdv_usd=55_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.05,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=50_000.0,
        alert_price_usd=0.05,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=1_900,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=125_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=5_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=140.0,
        raw={"source": "track"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=1_900)

    assert evaluation["is_hit"] is True
    assert evaluation["outcome_status"] == "hit_1h"
    assert evaluation["peak_market_cap_usd_1h"] == 120_000.0
    assert evaluation["gain_pct_1h"] == 140.0


def test_alert_outcome_stays_pending_then_hits_on_6h_path(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=80_000.0,
        fdv_usd=82_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.08,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=80_000.0,
        alert_price_usd=0.08,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=2_000,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=4_000.0,
        volume_h1_usd=15_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=50.0,
        raw={"source": "track"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=7_000,
        source_kind="token_primary_pair",
        market_cap_usd=500_000.0,
        fdv_usd=502_000.0,
        liquidity_usd=20_000.0,
        price_usd=0.5,
        volume_m5_usd=10_000.0,
        volume_h1_usd=50_000.0,
        price_change_m5_pct=60.0,
        price_change_h1_pct=400.0,
        raw={"source": "track"},
    )

    pending = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=6_000)
    hit = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=25_000)

    assert pending["is_hit"] is False
    assert pending["outcome_status"] == "pending_6h"
    assert hit["is_hit"] is True
    assert hit["outcome_status"] == "hit_6h"


def test_alert_6h_path_treats_five_x_as_four_hundred_percent_gain(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=80_000.0,
        fdv_usd=82_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.08,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=80_000.0,
        alert_price_usd=0.08,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=2_000,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=4_000.0,
        volume_h1_usd=15_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=50.0,
        raw={"source": "track"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=7_000,
        source_kind="token_primary_pair",
        market_cap_usd=400_000.0,
        fdv_usd=402_000.0,
        liquidity_usd=20_000.0,
        price_usd=0.4,
        volume_m5_usd=10_000.0,
        volume_h1_usd=50_000.0,
        price_change_m5_pct=60.0,
        price_change_h1_pct=400.0,
        raw={"source": "track"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=25_000)

    assert evaluation["is_hit"] is True
    assert evaluation["outcome_status"] == "hit_6h"
    assert evaluation["gain_pct_6h"] == 400.0


def test_alert_outcome_records_first_100k_crossing_inside_t0_1h_window(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=40_000.0,
        fdv_usd=42_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.04,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=60_000.0,
        alert_price_usd=0.06,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=2_000,
        source_kind="token_primary_pair",
        market_cap_usd=99_999.0,
        fdv_usd=100_999.0,
        liquidity_usd=11_000.0,
        price_usd=0.099999,
        volume_m5_usd=3_000.0,
        volume_h1_usd=10_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=70.0,
        raw={"source": "below_threshold"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=2_100,
        source_kind="token_primary_pair",
        market_cap_usd=101_000.0,
        fdv_usd=102_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.101,
        volume_m5_usd=4_000.0,
        volume_h1_usd=14_000.0,
        price_change_m5_pct=20.0,
        price_change_h1_pct=90.0,
        raw={"source": "first_cross"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=2_300,
        source_kind="token_primary_pair",
        market_cap_usd=130_000.0,
        fdv_usd=132_000.0,
        liquidity_usd=13_000.0,
        price_usd=0.13,
        volume_m5_usd=5_000.0,
        volume_h1_usd=18_000.0,
        price_change_m5_pct=25.0,
        price_change_h1_pct=116.0,
        raw={"source": "peak"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=2_400)

    assert evaluation["is_hit"] is True
    assert evaluation["outcome_status"] == "hit_1h"
    assert evaluation["first_market_cap_100k_usd_1h"] == 101_000.0
    assert evaluation["first_market_cap_100k_ts_1h"] == 2_100
    assert evaluation["peak_market_cap_usd_1h"] == 130_000.0


def test_alert_6h_path_requires_100k_crossing_inside_t0_1h_window(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=40_000.0,
        fdv_usd=42_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.04,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=40_000.0,
        alert_price_usd=0.04,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_700,
        source_kind="token_primary_pair",
        market_cap_usd=90_000.0,
        fdv_usd=91_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.09,
        volume_m5_usd=4_000.0,
        volume_h1_usd=15_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=125.0,
        raw={"source": "inside_t0_1h"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=7_000,
        source_kind="token_primary_pair",
        market_cap_usd=200_000.0,
        fdv_usd=202_000.0,
        liquidity_usd=18_000.0,
        price_usd=0.2,
        volume_m5_usd=8_000.0,
        volume_h1_usd=35_000.0,
        price_change_m5_pct=50.0,
        price_change_h1_pct=400.0,
        raw={"source": "after_t0_1h"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=25_000)

    assert evaluation["is_hit"] is False
    assert evaluation["outcome_status"] == "miss_low_peak_mc"
    assert evaluation["first_market_cap_100k_ts_1h"] is None


def test_alert_1h_window_ends_at_session_t0_plus_1h_for_delayed_alert(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=40_000.0,
        fdv_usd=42_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.04,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=50_000.0,
        alert_price_usd=0.05,
        decision_context={"reason": "delayed alert"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_550,
        source_kind="token_primary_pair",
        market_cap_usd=90_000.0,
        fdv_usd=91_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.09,
        volume_m5_usd=4_000.0,
        volume_h1_usd=15_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=80.0,
        raw={"source": "inside_t0_1h"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_950,
        source_kind="token_primary_pair",
        market_cap_usd=140_000.0,
        fdv_usd=141_000.0,
        liquidity_usd=14_000.0,
        price_usd=0.14,
        volume_m5_usd=6_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=180.0,
        raw={"source": "after_t0_1h"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=5_000)

    assert evaluation["is_hit"] is False
    assert evaluation["outcome_status"] == "miss_low_peak_mc"
    assert evaluation["peak_market_cap_usd_1h"] == 90_000.0
    assert evaluation["peak_market_cap_ts_1h"] == 4_550


def test_alert_6h_window_ends_at_session_t0_plus_6h_for_delayed_alert(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=20.0,
        market_cap_usd=80_000.0,
        fdv_usd=82_000.0,
        liquidity_usd=10_000.0,
        price_usd=0.08,
        raw={"source": "board"},
    )
    alert = store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_600,
        alert_market_cap_usd=80_000.0,
        alert_price_usd=0.08,
        decision_context={"reason": "delayed alert"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_550,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=4_000.0,
        volume_h1_usd=15_000.0,
        price_change_m5_pct=18.0,
        price_change_h1_pct=50.0,
        raw={"source": "inside_t0_1h"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=22_550,
        source_kind="token_primary_pair",
        market_cap_usd=390_000.0,
        fdv_usd=392_000.0,
        liquidity_usd=20_000.0,
        price_usd=0.39,
        volume_m5_usd=10_000.0,
        volume_h1_usd=50_000.0,
        price_change_m5_pct=60.0,
        price_change_h1_pct=480.0,
        raw={"source": "inside_t0_6h"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=22_650,
        source_kind="token_primary_pair",
        market_cap_usd=500_000.0,
        fdv_usd=502_000.0,
        liquidity_usd=21_000.0,
        price_usd=0.50,
        volume_m5_usd=11_000.0,
        volume_h1_usd=55_000.0,
        price_change_m5_pct=65.0,
        price_change_h1_pct=525.0,
        raw={"source": "after_t0_6h"},
    )

    evaluation = store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=22_700)

    assert evaluation["is_hit"] is False
    assert evaluation["outcome_status"] == "miss_6h"
    assert evaluation["peak_market_cap_usd_6h"] == 390_000.0
    assert evaluation["peak_market_cap_ts_6h"] == 22_550


def test_session_finalization_uses_6h_after_first_seen_or_latest_alert(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    no_alert = store.upsert_board_observation(
        token_address="0xnoalert",
        pair_address="0xpair1",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="NA",
        token_name="No Alert",
        price_change_pct=8.0,
        market_cap_usd=12_000.0,
        fdv_usd=13_000.0,
        liquidity_usd=6_000.0,
        price_usd=0.012,
        raw={"source": "board"},
    )
    with_alert = store.upsert_board_observation(
        token_address="0xwithalert",
        pair_address="0xpair2",
        timeframe="m5",
        observed_at_ts=2_000,
        board_rank=1,
        symbol="WA",
        token_name="With Alert",
        price_change_pct=12.0,
        market_cap_usd=20_000.0,
        fdv_usd=22_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.02,
        raw={"source": "board"},
    )
    store.record_strategy_alert(
        session_id=int(with_alert["session_id"]),
        strategy_name="precision_v1",
        token_address="0xwithalert",
        pair_address="0xpair2",
        alert_emitted_at=5_000,
        alert_market_cap_usd=20_000.0,
        alert_price_usd=0.02,
        decision_context={"reason": "test"},
    )

    assert store.session_should_finalize(session_id=int(no_alert["session_id"]), current_ts=22_599) is False
    assert store.session_should_finalize(session_id=int(no_alert["session_id"]), current_ts=22_600) is True
    assert store.session_should_finalize(session_id=int(with_alert["session_id"]), current_ts=26_599) is False
    assert store.session_should_finalize(session_id=int(with_alert["session_id"]), current_ts=26_600) is True


def test_finalize_session_marks_severe_miss_when_gold_dog_has_no_timely_alert(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=8.0,
        market_cap_usd=80_000.0,
        fdv_usd=82_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.08,
        raw={"source": "board"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=1_200,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=8_500.0,
        price_usd=0.12,
        volume_m5_usd=2_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=15.0,
        price_change_h1_pct=25.0,
        raw={"source": "track"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=7_000,
        source_kind="token_primary_pair",
        market_cap_usd=500_000.0,
        fdv_usd=502_000.0,
        liquidity_usd=15_000.0,
        price_usd=0.5,
        volume_m5_usd=10_000.0,
        volume_h1_usd=45_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=550.0,
        raw={"source": "track"},
    )

    outcome = store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=9_000)
    severe = store.refresh_severe_miss(session_id=int(session["session_id"]))

    assert outcome["qualifies_gold_dog"] is True
    assert outcome["qualification_path"] == "6h"
    assert severe["is_severe_miss"] is True


def test_session_gold_outcome_treats_five_x_as_four_hundred_percent_gain(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=8.0,
        market_cap_usd=80_000.0,
        fdv_usd=82_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.08,
        raw={"source": "board"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=1_200,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=8_500.0,
        price_usd=0.12,
        volume_m5_usd=2_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=15.0,
        price_change_h1_pct=25.0,
        raw={"source": "track"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=7_000,
        source_kind="token_primary_pair",
        market_cap_usd=400_000.0,
        fdv_usd=402_000.0,
        liquidity_usd=15_000.0,
        price_usd=0.4,
        volume_m5_usd=10_000.0,
        volume_h1_usd=45_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=400.0,
        raw={"source": "track"},
    )

    outcome = store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=9_000)

    assert outcome["qualifies_gold_dog"] is True
    assert outcome["qualification_path"] == "6h"
    assert outcome["gain_pct_6h"] == 400.0


def test_timely_alert_prevents_severe_miss(tmp_path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    session = store.upsert_board_observation(
        token_address="0xtoken",
        pair_address="0xpair",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="AAA",
        token_name="Alpha",
        price_change_pct=8.0,
        market_cap_usd=20_000.0,
        fdv_usd=22_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.02,
        raw={"source": "board"},
    )
    store.record_strategy_alert(
        session_id=int(session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xtoken",
        pair_address="0xpair",
        alert_emitted_at=1_500,
        alert_market_cap_usd=22_000.0,
        alert_price_usd=0.022,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(session["session_id"]),
        token_address="0xtoken",
        pair_address="0xpair",
        tracked_at_ts=4_000,
        source_kind="token_primary_pair",
        market_cap_usd=130_000.0,
        fdv_usd=132_000.0,
        liquidity_usd=15_000.0,
        price_usd=0.13,
        volume_m5_usd=10_000.0,
        volume_h1_usd=45_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=550.0,
        raw={"source": "track"},
    )

    outcome = store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=9_000)
    severe = store.refresh_severe_miss(session_id=int(session["session_id"]))

    assert outcome["qualifies_gold_dog"] is True
    assert severe["is_severe_miss"] is False
