from dexscreen.models import LivePoolSnapshot
from dexscreen.movers import build_one_minute_mover


def test_build_one_minute_mover_uses_previous_snapshot_price() -> None:
    current = LivePoolSnapshot(
        chain="ethereum",
        dex="uniswap",
        pool_address="0xpool",
        token_address="0xtoken",
        symbol="AAA",
        token_name="Alpha",
        quote_token_address="0xweth",
        pair_created_ts=1_700_000_000,
        price_usd=1.5,
        market_cap_usd=1_500_000.0,
        fdv_usd=1_500_000.0,
        liquidity_usd=100_000.0,
        volume_m5_usd=40_000.0,
        volume_h1_usd=100_000.0,
        price_change_m5_pct=10.0,
        price_change_h1_pct=20.0,
        tx_buys_m5=10,
        tx_sells_m5=2,
        normalized_total_supply=1_000_000.0,
        raw={},
    )

    mover = build_one_minute_mover(
        current=current,
        current_ts=1000,
        previous_snapshot={"ts": 940, "price_usd": 1.0},
    )

    assert mover is not None
    assert mover.pool_address == "0xpool"
    assert mover.previous_ts == 940
    assert mover.current_ts == 1000
    assert mover.previous_price_usd == 1.0
    assert mover.current_price_usd == 1.5
    assert round(mover.one_minute_diff_pct, 2) == 50.0
