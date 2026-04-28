from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from time import time
from typing import Deque

from dexscreen.market import calculate_market_cap
from dexscreen.models import OldCoinRevivalAlert, PoolMetadata, PricePoint


@dataclass(slots=True)
class OldCoinRevivalConfig:
    min_pair_age_days: int = 180
    min_market_cap_usd: float = 100_000.0
    min_rolling_5m_volume_usd: float = 15_000.0
    min_rolling_5m_return_pct: float = 20.0
    min_breakout_pct: float = 2.0


class OldCoinRevivalDetector:
    def __init__(self, config: OldCoinRevivalConfig | None = None) -> None:
        self.config = config or OldCoinRevivalConfig()
        self._prices: dict[str, Deque[PricePoint]] = defaultdict(deque)
        self._candles: dict[str, Deque[list[float]]] = defaultdict(deque)

    def ingest_candle(self, *, metadata: PoolMetadata, candle: list[float]) -> OldCoinRevivalAlert | None:
        ts, op, high, low, close, volume = candle
        pool_key = metadata.pool_address.lower()
        candles = self._candles[pool_key]
        candles.append(candle)
        cutoff = int(ts) - 3600
        while candles and candles[0][0] < cutoff:
            candles.popleft()

        recent_5m = [row for row in candles if row[0] >= int(ts) - 300]
        if len(recent_5m) < 6:
            return None

        rolling_5m_volume = sum(float(row[5]) for row in recent_5m)
        start_open = float(recent_5m[0][1])
        rolling_5m_return = ((float(close) / start_open) - 1.0) * 100.0 if start_open > 0 else 0.0
        prior_30m = [row for row in candles if int(ts) - 1800 <= row[0] < int(ts)]
        if not prior_30m:
            return None
        prev_30m_high = max(float(row[2]) for row in prior_30m)
        breakout_pct = ((float(close) / prev_30m_high) - 1.0) * 100.0 if prev_30m_high > 0 else 0.0

        current_mc = calculate_market_cap(float(close), metadata.normalized_total_supply or 0.0)
        price_point = PricePoint(ts=int(ts), price_usd=float(close), market_cap_usd=current_mc)
        prices = self._prices[pool_key]
        prices.append(price_point)
        while prices and prices[0].ts < cutoff:
            prices.popleft()

        return self._evaluate(
            metadata=metadata,
            ts=int(ts),
            price_usd=float(close),
            market_cap_usd=current_mc,
            liquidity_usd=None,
            rolling_5m_volume_usd=rolling_5m_volume,
            rolling_5m_return_pct=rolling_5m_return,
            breakout_pct=breakout_pct,
        )

    def ingest_snapshot(
        self,
        *,
        metadata: PoolMetadata,
        ts: int | None,
        price_usd: float,
        market_cap_usd: float,
        liquidity_usd: float | None,
        rolling_5m_volume_usd: float,
        rolling_5m_return_pct: float,
    ) -> OldCoinRevivalAlert | None:
        current_ts = int(ts or time())
        pool_key = metadata.pool_address.lower()
        prices = self._prices[pool_key]
        prior_30m_prices = [row for row in prices if current_ts - 1800 <= row.ts < current_ts]
        breakout_pct = 0.0
        if prior_30m_prices:
            prev_30m_high = max(row.price_usd for row in prior_30m_prices)
            if prev_30m_high > 0:
                breakout_pct = ((price_usd / prev_30m_high) - 1.0) * 100.0
        prices.append(PricePoint(ts=current_ts, price_usd=price_usd, market_cap_usd=market_cap_usd))
        while prices and prices[0].ts < current_ts - 3600:
            prices.popleft()

        return self._evaluate(
            metadata=metadata,
            ts=current_ts,
            price_usd=price_usd,
            market_cap_usd=market_cap_usd,
            liquidity_usd=liquidity_usd,
            rolling_5m_volume_usd=rolling_5m_volume_usd,
            rolling_5m_return_pct=rolling_5m_return_pct,
            breakout_pct=breakout_pct,
        )

    def _evaluate(
        self,
        *,
        metadata: PoolMetadata,
        ts: int,
        price_usd: float,
        market_cap_usd: float,
        liquidity_usd: float | None,
        rolling_5m_volume_usd: float,
        rolling_5m_return_pct: float,
        breakout_pct: float,
    ) -> OldCoinRevivalAlert | None:
        now_ts = int(time())
        pair_age_days = max(0.0, (now_ts - metadata.pair_created_ts) / 86400.0) if metadata.pair_created_ts else 0.0
        cfg = self.config
        if pair_age_days < cfg.min_pair_age_days:
            return None
        if market_cap_usd < cfg.min_market_cap_usd:
            return None
        if rolling_5m_volume_usd < cfg.min_rolling_5m_volume_usd:
            return None
        if rolling_5m_return_pct < cfg.min_rolling_5m_return_pct:
            return None
        if breakout_pct < cfg.min_breakout_pct:
            return None
        return OldCoinRevivalAlert(
            detector="old_coin_revival",
            chain=metadata.chain,
            dex=metadata.dex,
            pool_address=metadata.pool_address.lower(),
            token_address=metadata.base_token_address.lower(),
            symbol=metadata.base_token_symbol,
            token_name=metadata.base_token_name,
            trigger_ts=ts,
            price_usd=price_usd,
            market_cap_usd=market_cap_usd,
            liquidity_usd=liquidity_usd,
            rolling_5m_volume_usd=rolling_5m_volume_usd,
            rolling_5m_return_pct=rolling_5m_return_pct,
            breakout_pct=breakout_pct,
            pair_age_days=pair_age_days,
            payload={},
        )
