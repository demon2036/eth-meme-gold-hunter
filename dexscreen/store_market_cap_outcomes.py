from __future__ import annotations

import json
from typing import Any

from dexscreen.store_outcome_stats import (
    _classify_gold_dog_success,
    _max_optional_int,
    _needs_observed_holder_count_for_gold_dog,
    _optional_int,
)


class MarketCapOutcomeMixin:
    def _calculate_market_cap_outcome(
        self,
        *,
        pool_address: str,
        trigger_ts: int,
        current_ts: int,
        alert_market_cap: float,
        payload_json: str,
        window_seconds: int,
        success_gain_pct: float,
        pending_status: str = "pending_1h",
    ) -> dict[str, Any]:
        try:
            payload = json.loads(payload_json or "{}")
        except json.JSONDecodeError:
            payload = {}
        holder_count = _optional_int(payload.get("holder_count"))
        window_end_ts = int(trigger_ts) + int(window_seconds)
        observed_end_ts = min(int(current_ts), window_end_ts)
        peak = self.find_peak_market_cap_in_window(
            pool_address=pool_address,
            min_ts=int(trigger_ts),
            max_ts=observed_end_ts,
        )
        peak_market_cap = float((peak or {}).get("market_cap_usd") or alert_market_cap or 0.0)
        peak_market_cap_ts = int((peak or {}).get("ts") or int(trigger_ts))
        gain_pct = (
            ((peak_market_cap / alert_market_cap) - 1.0) * 100.0
            if alert_market_cap > 0 and peak_market_cap > 0
            else 0.0
        )
        gain_pct = round(gain_pct, 6)
        success = alert_market_cap > 0 and gain_pct >= float(success_gain_pct)
        if success:
            status = "hit_100"
        elif int(current_ts) >= window_end_ts:
            status = "miss_100"
        else:
            status = pending_status
        if _needs_observed_holder_count_for_gold_dog(
            success=success,
            holder_count=holder_count,
            peak_market_cap=peak_market_cap,
        ):
            holder_count = _max_optional_int(
                holder_count,
                self.find_max_holder_count_in_window(
                    pool_address=pool_address,
                    min_ts=int(trigger_ts),
                    max_ts=observed_end_ts,
                ),
            )
        gold_dog_success, gold_dog_status = _classify_gold_dog_success(
            status=status,
            success=success,
            holder_count=holder_count,
            peak_market_cap=peak_market_cap,
        )
        return {
            "window_end_ts": window_end_ts,
            "status": status,
            "success": bool(success),
            "peak_market_cap_usd": peak_market_cap,
            "peak_market_cap_ts": peak_market_cap_ts,
            "gain_pct": gain_pct,
            "evaluated_at_ts": int(current_ts),
            "holder_count": holder_count,
            "gold_dog_success": bool(gold_dog_success),
            "gold_dog_status": gold_dog_status,
        }
