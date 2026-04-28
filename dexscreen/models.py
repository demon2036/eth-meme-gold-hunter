from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PoolMetadata:
    chain: str
    dex: str
    pool_address: str
    base_token_address: str
    base_token_symbol: str
    base_token_name: str
    quote_token_address: str
    pair_created_ts: int
    normalized_total_supply: float | None = None

    @property
    def pair_age_days(self) -> float:
        from time import time

        if self.pair_created_ts <= 0:
            return 0.0
        return max(0.0, (time() - self.pair_created_ts) / 86400.0)


@dataclass(slots=True)
class McAlignment:
    calculated_market_cap: float
    reference_market_cap: float
    absolute_diff: float
    percent_diff: float


@dataclass(slots=True)
class OldCoinRevivalAlert:
    detector: str
    chain: str
    dex: str
    pool_address: str
    token_address: str
    symbol: str
    token_name: str
    trigger_ts: int
    price_usd: float
    market_cap_usd: float
    liquidity_usd: float | None
    rolling_5m_volume_usd: float
    rolling_5m_return_pct: float
    breakout_pct: float
    pair_age_days: float
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class LivePoolSnapshot:
    chain: str
    dex: str
    pool_address: str
    token_address: str
    symbol: str
    token_name: str
    quote_token_address: str
    pair_created_ts: int
    price_usd: float
    market_cap_usd: float | None
    fdv_usd: float | None
    liquidity_usd: float | None
    volume_m5_usd: float | None
    volume_h1_usd: float | None
    price_change_m5_pct: float | None
    price_change_h1_pct: float | None
    tx_buys_m5: int | None
    tx_sells_m5: int | None
    normalized_total_supply: float | None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PricePoint:
    ts: int
    price_usd: float
    market_cap_usd: float


@dataclass(slots=True)
class TrendingTokenCandidate:
    token_address: str
    symbol: str
    token_name: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class OneMinuteMover:
    chain: str
    dex: str
    pool_address: str
    token_address: str
    symbol: str
    token_name: str
    pair_created_ts: int
    current_ts: int
    previous_ts: int
    current_price_usd: float
    previous_price_usd: float
    one_minute_diff_pct: float
    market_cap_usd: float | None
    liquidity_usd: float | None
    volume_m5_usd: float | None
    tx_buys_m5: int | None
    tx_sells_m5: int | None
    raw: dict[str, Any] = field(default_factory=dict)
