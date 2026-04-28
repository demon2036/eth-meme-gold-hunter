from __future__ import annotations

from dexscreen.models import McAlignment


def calculate_market_cap(price_usd: float, normalized_total_supply: float) -> float:
    return float(price_usd) * float(normalized_total_supply)


def infer_normalized_total_supply(
    *,
    price_usd: float | None,
    market_cap_usd: float | None = None,
    fdv_usd: float | None = None,
    normalized_total_supply: float | None = None,
) -> float | None:
    if normalized_total_supply and normalized_total_supply > 0:
        return float(normalized_total_supply)
    if price_usd and price_usd > 0:
        reference = market_cap_usd if market_cap_usd and market_cap_usd > 0 else fdv_usd
        if reference and reference > 0:
            return float(reference) / float(price_usd)
    return None


def mc_alignment(*, price_usd: float, normalized_total_supply: float, reference_market_cap: float) -> McAlignment:
    calculated = calculate_market_cap(price_usd, normalized_total_supply)
    absolute_diff = abs(calculated - float(reference_market_cap))
    percent_diff = 0.0
    if reference_market_cap:
        percent_diff = (absolute_diff / float(reference_market_cap)) * 100.0
    return McAlignment(
        calculated_market_cap=calculated,
        reference_market_cap=float(reference_market_cap),
        absolute_diff=absolute_diff,
        percent_diff=percent_diff,
    )
