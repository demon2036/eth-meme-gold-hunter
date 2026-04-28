from __future__ import annotations

import json
from pathlib import Path

from dexscreen.detectors.old_coin_revival import OldCoinRevivalConfig, OldCoinRevivalDetector
from dexscreen.models import PoolMetadata


def test_detector_triggers_on_michael_replay_fixture() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "michael_minute_20260422_0200_0300.json"
    minute_candles = json.loads(fixture_path.read_text())

    detector = OldCoinRevivalDetector(
        OldCoinRevivalConfig(
            min_pair_age_days=180,
            min_market_cap_usd=100_000,
            min_rolling_5m_volume_usd=15_000,
            min_rolling_5m_return_pct=20.0,
            min_breakout_pct=2.0,
        )
    )
    metadata = PoolMetadata(
        chain="ethereum",
        dex="uniswap_v3",
        pool_address="0xbd7fdcc5bce26b1d99f2ba4e7d6a9f490832502c",
        base_token_address="0x616af7d50674429318cfde85f632e6d0de4e6f76",
        base_token_symbol="Michael",
        base_token_name="Michael Jackson",
        quote_token_address="0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
        pair_created_ts=1698917459,
        normalized_total_supply=1_000_000_000.0,
    )

    first_alert = None
    for candle in minute_candles:
        alert = detector.ingest_candle(metadata=metadata, candle=candle)
        if alert is not None:
            first_alert = alert
            break

    assert first_alert is not None
    assert first_alert.pool_address == metadata.pool_address
    assert first_alert.trigger_ts == 1776850380
    assert round(first_alert.market_cap_usd, 3) == round(154_951.55542210198, 3)
    assert first_alert.rolling_5m_volume_usd > 31_000
    assert first_alert.rolling_5m_return_pct > 70.0
    assert first_alert.breakout_pct > 9.0
