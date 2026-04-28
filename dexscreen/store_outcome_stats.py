from __future__ import annotations

from typing import Any

GOLD_DOG_MIN_HOLDERS = 100
GOLD_DOG_MIN_PEAK_MARKET_CAP_USD = 100_000.0


def _empty_outcome_stats() -> dict[str, Any]:
    return {
        "total_alerts": 0,
        "completed_alerts": 0,
        "pending_alerts": 0,
        "hit_alerts": 0,
        "miss_alerts": 0,
        "hit_rate_pct": 0.0,
        "gold_dog_hit_alerts": 0,
        "gold_dog_miss_alerts": 0,
        "gold_dog_hit_rate_pct": 0.0,
    }


def _finalize_outcome_stats(stats: dict[str, Any]) -> dict[str, Any]:
    completed = int(stats.get("completed_alerts") or 0)
    hits = int(stats.get("hit_alerts") or 0)
    gold_hits = int(stats.get("gold_dog_hit_alerts") or 0)
    stats["hit_rate_pct"] = round((hits / completed) * 100.0, 2) if completed > 0 else 0.0
    stats["gold_dog_miss_alerts"] = max(0, completed - gold_hits)
    stats["gold_dog_hit_rate_pct"] = round((gold_hits / completed) * 100.0, 2) if completed > 0 else 0.0
    return stats


def _market_cap_bucket_key(value: float) -> str:
    market_cap = float(value or 0.0)
    if market_cap < 20_000:
        return "lt_20k"
    if market_cap < 50_000:
        return "20k_to_50k"
    if market_cap < 100_000:
        return "50k_to_100k"
    if market_cap < 250_000:
        return "100k_to_250k"
    return "250k_plus"


def _kol_bucket_key(value: int) -> str:
    count = int(value or 0)
    if count <= 0:
        return "0"
    if count <= 2:
        return "1_to_2"
    if count <= 5:
        return "3_to_5"
    return "6_plus"


def _one_minute_diff_bucket_key(value: float) -> str:
    diff = float(value or 0.0)
    if diff < 20.0:
        return "lt_20"
    if diff < 50.0:
        return "20_to_50"
    if diff < 100.0:
        return "50_to_100"
    return "100_plus"


def _m5_change_bucket_key(value: float) -> str:
    change = float(value or 0.0)
    if change < 15.0:
        return "lt_15"
    if change < 30.0:
        return "15_to_30"
    if change < 60.0:
        return "30_to_60"
    return "60_plus"


def _record_outcome_stats(stats: dict[str, Any], *, status: str, gold_dog_success: bool = False) -> None:
    stats["total_alerts"] = int(stats.get("total_alerts") or 0) + 1
    if status == "hit_100":
        stats["completed_alerts"] = int(stats.get("completed_alerts") or 0) + 1
        stats["hit_alerts"] = int(stats.get("hit_alerts") or 0) + 1
        if gold_dog_success:
            stats["gold_dog_hit_alerts"] = int(stats.get("gold_dog_hit_alerts") or 0) + 1
    elif status == "miss_100":
        stats["completed_alerts"] = int(stats.get("completed_alerts") or 0) + 1
        stats["miss_alerts"] = int(stats.get("miss_alerts") or 0) + 1
    else:
        stats["pending_alerts"] = int(stats.get("pending_alerts") or 0) + 1


def _optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _max_optional_int(*values: int | None) -> int | None:
    present = [int(value) for value in values if value is not None]
    return max(present) if present else None


def _classify_gold_dog_success(*, status: str, success: bool, holder_count: int | None, peak_market_cap: float) -> tuple[bool, str]:
    if status.startswith("pending"):
        return False, status
    if not success:
        return False, "price_miss"
    if float(peak_market_cap or 0.0) < GOLD_DOG_MIN_PEAK_MARKET_CAP_USD:
        return False, "price_hit_peak_market_cap_below_100k"
    if holder_count is None:
        return False, "price_hit_holder_count_unknown"
    if int(holder_count) <= GOLD_DOG_MIN_HOLDERS:
        return False, "price_hit_holder_count_too_low"
    return True, "gold_dog_hit"


def _needs_observed_holder_count_for_gold_dog(*, success: bool, holder_count: int | None, peak_market_cap: float) -> bool:
    return (
        bool(success)
        and float(peak_market_cap or 0.0) >= GOLD_DOG_MIN_PEAK_MARKET_CAP_USD
        and (holder_count is None or int(holder_count) <= GOLD_DOG_MIN_HOLDERS)
    )


def _pick_threshold_suggestion(
    *,
    groups: dict[str, dict[str, Any]],
    order: list[str],
    values: dict[str, float | None],
    fallback_value: float | None,
    prefer_higher_bucket: bool,
) -> dict[str, Any]:
    ranked: list[tuple[float, int, int, str]] = []
    for index, key in enumerate(order):
        stats = groups.get(key) or {}
        completed = int(stats.get("completed_alerts") or 0)
        if completed <= 0:
            continue
        rank_index = index if prefer_higher_bucket else -index
        ranked.append((float(stats.get("hit_rate_pct") or 0.0), completed, rank_index, key))
    if not ranked:
        return {
            "value": fallback_value,
            "bucket": "",
            "hit_rate_pct": 0.0,
            "completed_alerts": 0,
            "hit_alerts": 0,
            "total_alerts": 0,
        }
    _, _, _, key = max(ranked)
    stats = groups.get(key) or {}
    return {
        "value": values.get(key),
        "bucket": key,
        "hit_rate_pct": float(stats.get("hit_rate_pct") or 0.0),
        "completed_alerts": int(stats.get("completed_alerts") or 0),
        "hit_alerts": int(stats.get("hit_alerts") or 0),
        "total_alerts": int(stats.get("total_alerts") or 0),
    }


def _build_threshold_suggestions(
    *,
    by_market_cap_bucket: dict[str, dict[str, Any]],
    by_kol_bucket: dict[str, dict[str, Any]],
    by_one_minute_diff_bucket: dict[str, dict[str, Any]],
    by_m5_change_bucket: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "one_minute_diff_pct_min": _pick_threshold_suggestion(
            groups=by_one_minute_diff_bucket,
            order=["lt_20", "20_to_50", "50_to_100", "100_plus"],
            values={"lt_20": 20.0, "20_to_50": 20.0, "50_to_100": 50.0, "100_plus": 100.0},
            fallback_value=20.0,
            prefer_higher_bucket=True,
        ),
        "m5_change_pct_min": _pick_threshold_suggestion(
            groups=by_m5_change_bucket,
            order=["lt_15", "15_to_30", "30_to_60", "60_plus"],
            values={"lt_15": 15.0, "15_to_30": 15.0, "30_to_60": 30.0, "60_plus": 60.0},
            fallback_value=15.0,
            prefer_higher_bucket=True,
        ),
        "kols_min": _pick_threshold_suggestion(
            groups=by_kol_bucket,
            order=["0", "1_to_2", "3_to_5", "6_plus"],
            values={"0": 0, "1_to_2": 1, "3_to_5": 3, "6_plus": 6},
            fallback_value=3,
            prefer_higher_bucket=True,
        ),
        "market_cap_max_usd": _pick_threshold_suggestion(
            groups=by_market_cap_bucket,
            order=["lt_20k", "20k_to_50k", "50k_to_100k", "100k_to_250k", "250k_plus"],
            values={"lt_20k": 20_000.0, "20k_to_50k": 50_000.0, "50k_to_100k": 100_000.0, "100k_to_250k": 250_000.0, "250k_plus": 100_000_000.0},
            fallback_value=100_000_000.0,
            prefer_higher_bucket=False,
        ),
    }
