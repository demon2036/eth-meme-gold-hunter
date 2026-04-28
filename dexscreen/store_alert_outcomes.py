from __future__ import annotations

import json
from typing import Any

from dexscreen.store_outcome_stats import (
    _build_threshold_suggestions,
    _classify_gold_dog_success,
    _empty_outcome_stats,
    _finalize_outcome_stats,
    _kol_bucket_key,
    _m5_change_bucket_key,
    _market_cap_bucket_key,
    _max_optional_int,
    _needs_observed_holder_count_for_gold_dog,
    _one_minute_diff_bucket_key,
    _optional_int,
    _record_outcome_stats,
)


class AlertOutcomeStoreMixin:
    def refresh_alert_outcome(
        self,
        *,
        detector: str,
        pool_address: str,
        trigger_ts: int,
        current_ts: int,
        window_seconds: int = 3600,
        success_gain_pct: float = 100.0,
    ) -> dict[str, Any] | None:
        alert = self.db.execute(
            "SELECT * FROM alerts WHERE detector=? AND pool_address=? AND trigger_ts=?",
            (detector, pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if alert is None:
            return None
        existing = self.db.execute(
            "SELECT * FROM alert_outcomes WHERE detector=? AND pool_address=? AND trigger_ts=?",
            (detector, pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if existing is not None and int(existing["evaluated_at_ts"] or 0) > int(current_ts):
            return {
                "detector": detector,
                "pool_address": pool_address.lower(),
                "trigger_ts": int(trigger_ts),
                "window_end_ts": int(existing["window_end_ts"]),
                "status": str(existing["status"] or ""),
                "success": bool(existing["success"]),
                "peak_market_cap_usd": float(existing["peak_market_cap_usd"] or 0.0),
                "peak_market_cap_ts": int(existing["peak_market_cap_ts"] or 0),
                "gain_pct": float(existing["gain_pct"] or 0.0),
                "evaluated_at_ts": int(existing["evaluated_at_ts"]),
                "holder_count": existing["holder_count"],
                "gold_dog_success": bool(existing["gold_dog_success"]),
                "gold_dog_status": str(existing["gold_dog_status"] or ""),
            }

        alert_market_cap = float(alert["market_cap_usd"] or 0.0)
        try:
            alert_payload = json.loads(alert["payload_json"] or "{}")
        except json.JSONDecodeError:
            alert_payload = {}
        holder_count = _optional_int(alert_payload.get("holder_count"))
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
            status = "pending_1h"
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

        self.db.execute(
            "INSERT INTO alert_outcomes("
            "detector, pool_address, trigger_ts, window_end_ts, status, success, "
            "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
            "holder_count, gold_dog_success, gold_dog_status"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(detector, pool_address, trigger_ts) DO UPDATE SET "
            "window_end_ts=excluded.window_end_ts, status=excluded.status, success=excluded.success, "
            "peak_market_cap_usd=excluded.peak_market_cap_usd, peak_market_cap_ts=excluded.peak_market_cap_ts, "
            "gain_pct=excluded.gain_pct, evaluated_at_ts=excluded.evaluated_at_ts, "
            "holder_count=excluded.holder_count, gold_dog_success=excluded.gold_dog_success, "
            "gold_dog_status=excluded.gold_dog_status",
            (
                detector,
                pool_address.lower(),
                int(trigger_ts),
                window_end_ts,
                status,
                1 if success else 0,
                peak_market_cap,
                peak_market_cap_ts,
                gain_pct,
                int(current_ts),
                holder_count,
                1 if gold_dog_success else 0,
                gold_dog_status,
            ),
        )
        self.db.commit()
        return {
            "detector": detector,
            "pool_address": pool_address.lower(),
            "trigger_ts": int(trigger_ts),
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

    def refresh_alert_outcome_6h(
        self,
        *,
        detector: str,
        pool_address: str,
        trigger_ts: int,
        current_ts: int,
        window_seconds: int = 21600,
        success_gain_pct: float = 100.0,
    ) -> dict[str, Any] | None:
        alert = self.db.execute(
            "SELECT * FROM alerts WHERE detector=? AND pool_address=? AND trigger_ts=?",
            (detector, pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if alert is None:
            return None
        existing = self.db.execute(
            "SELECT * FROM alert_outcomes WHERE detector=? AND pool_address=? AND trigger_ts=?",
            (detector, pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if existing is not None and int(existing["evaluated_at_ts_6h"] or 0) > int(current_ts):
            return {
                "detector": detector,
                "pool_address": pool_address.lower(),
                "trigger_ts": int(trigger_ts),
                "window_end_ts": int(existing["window_end_ts_6h"]),
                "status": str(existing["status_6h"] or ""),
                "success": bool(existing["success_6h"]),
                "peak_market_cap_usd": float(existing["peak_market_cap_usd_6h"] or 0.0),
                "peak_market_cap_ts": int(existing["peak_market_cap_ts_6h"] or 0),
                "gain_pct": float(existing["gain_pct_6h"] or 0.0),
                "evaluated_at_ts": int(existing["evaluated_at_ts_6h"]),
                "holder_count": existing["holder_count"],
                "gold_dog_success": bool(existing["gold_dog_success_6h"]),
                "gold_dog_status": str(existing["gold_dog_status_6h"] or ""),
            }

        self.refresh_alert_outcome(
            detector=detector,
            pool_address=pool_address,
            trigger_ts=trigger_ts,
            current_ts=current_ts,
            success_gain_pct=success_gain_pct,
        )
        outcome = self._calculate_market_cap_outcome(
            pool_address=pool_address,
            trigger_ts=trigger_ts,
            current_ts=current_ts,
            alert_market_cap=float(alert["market_cap_usd"] or 0.0),
            payload_json=str(alert["payload_json"] or "{}"),
            window_seconds=int(window_seconds),
            success_gain_pct=float(success_gain_pct),
            pending_status="pending_6h",
        )
        self.db.execute(
            "UPDATE alert_outcomes SET "
            "window_end_ts_6h=?, status_6h=?, success_6h=?, peak_market_cap_usd_6h=?, "
            "peak_market_cap_ts_6h=?, gain_pct_6h=?, evaluated_at_ts_6h=?, "
            "holder_count=?, gold_dog_success_6h=?, gold_dog_status_6h=? "
            "WHERE detector=? AND pool_address=? AND trigger_ts=?",
            (
                outcome["window_end_ts"],
                outcome["status"],
                1 if outcome["success"] else 0,
                outcome["peak_market_cap_usd"],
                outcome["peak_market_cap_ts"],
                outcome["gain_pct"],
                outcome["evaluated_at_ts"],
                outcome["holder_count"],
                1 if outcome["gold_dog_success"] else 0,
                outcome["gold_dog_status"],
                detector,
                pool_address.lower(),
                int(trigger_ts),
            ),
        )
        self.db.commit()
        return {
            "detector": detector,
            "pool_address": pool_address.lower(),
            "trigger_ts": int(trigger_ts),
            **outcome,
        }

    def summarize_alert_outcomes(
        self,
        *,
        current_ts: int,
        window_seconds: int = 3600,
        success_gain_pct: float = 100.0,
        detectors: tuple[str, ...] | list[str] | set[str] | None = None,
    ) -> dict[str, Any]:
        detector_filter = [str(detector) for detector in (detectors or []) if str(detector)]
        if detector_filter:
            placeholders = ", ".join("?" for _ in detector_filter)
            alert_rows = self.db.execute(
                "SELECT detector, pool_address, trigger_ts, market_cap_usd, payload_json "
                f"FROM alerts WHERE detector IN ({placeholders}) ORDER BY trigger_ts ASC",
                detector_filter,
            ).fetchall()
        else:
            alert_rows = self.db.execute(
                "SELECT detector, pool_address, trigger_ts, market_cap_usd, payload_json "
                "FROM alerts ORDER BY trigger_ts ASC"
            ).fetchall()
        if detector_filter:
            outcome_rows = self.db.execute(
                "SELECT detector, pool_address, trigger_ts, status, gold_dog_success "
                f"FROM alert_outcomes WHERE detector IN ({placeholders})",
                detector_filter,
            ).fetchall()
        else:
            outcome_rows = self.db.execute(
                "SELECT detector, pool_address, trigger_ts, status, gold_dog_success FROM alert_outcomes"
            ).fetchall()
        outcomes_by_key = {
            (
                str(row["detector"] or ""),
                str(row["pool_address"] or "").lower(),
                int(row["trigger_ts"] or 0),
            ): row
            for row in outcome_rows
        }

        by_detector: dict[str, dict[str, Any]] = {}
        by_market_cap_bucket = {
            key: _empty_outcome_stats()
            for key in ("lt_20k", "20k_to_50k", "50k_to_100k", "100k_to_250k", "250k_plus")
        }
        by_kol_bucket = {
            key: _empty_outcome_stats()
            for key in ("0", "1_to_2", "3_to_5", "6_plus")
        }
        by_one_minute_diff_bucket = {
            key: _empty_outcome_stats()
            for key in ("lt_20", "20_to_50", "50_to_100", "100_plus")
        }
        by_m5_change_bucket = {
            key: _empty_outcome_stats()
            for key in ("lt_15", "15_to_30", "30_to_60", "60_plus")
        }
        summary = _empty_outcome_stats()

        for row in alert_rows:
            detector = str(row["detector"] or "")
            pool_address = str(row["pool_address"] or "")
            trigger_ts = int(row["trigger_ts"] or 0)
            market_cap_usd = float(row["market_cap_usd"] or 0.0)
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except json.JSONDecodeError:
                payload = {}

            existing = outcomes_by_key.get((detector, pool_address.lower(), trigger_ts))
            if existing is not None and str(existing["status"] or "") in {"hit_100", "miss_100"}:
                outcome = {
                    "status": str(existing["status"] or ""),
                    "gold_dog_success": bool(existing["gold_dog_success"]),
                }
            else:
                outcome = self.refresh_alert_outcome(
                    detector=detector,
                    pool_address=pool_address,
                    trigger_ts=trigger_ts,
                    current_ts=int(current_ts),
                    window_seconds=int(window_seconds),
                    success_gain_pct=float(success_gain_pct),
                )
            status = str((outcome or {}).get("status") or "pending_1h")
            gold_dog_success = bool((outcome or {}).get("gold_dog_success"))
            wallet_signal_count = max(
                int(payload.get("kols") or 0),
                int(payload.get("kol_hold_count") or 0),
                int(payload.get("smart_wallet_count") or 0),
            )
            one_minute_diff_pct = float(payload.get("one_minute_diff_pct") or 0.0)
            m5_change_pct = float(payload.get("m5_change_pct") or 0.0)

            _record_outcome_stats(summary, status=status, gold_dog_success=gold_dog_success)
            detector_stats = by_detector.setdefault(detector, _empty_outcome_stats())
            _record_outcome_stats(detector_stats, status=status, gold_dog_success=gold_dog_success)
            _record_outcome_stats(by_market_cap_bucket[_market_cap_bucket_key(market_cap_usd)], status=status, gold_dog_success=gold_dog_success)
            _record_outcome_stats(by_kol_bucket[_kol_bucket_key(wallet_signal_count)], status=status, gold_dog_success=gold_dog_success)
            _record_outcome_stats(
                by_one_minute_diff_bucket[_one_minute_diff_bucket_key(one_minute_diff_pct)],
                status=status,
                gold_dog_success=gold_dog_success,
            )
            _record_outcome_stats(by_m5_change_bucket[_m5_change_bucket_key(m5_change_pct)], status=status, gold_dog_success=gold_dog_success)

        summary = _finalize_outcome_stats(summary)
        by_detector = {key: _finalize_outcome_stats(value) for key, value in by_detector.items()}
        by_market_cap_bucket = {
            key: _finalize_outcome_stats(value) for key, value in by_market_cap_bucket.items()
        }
        by_kol_bucket = {key: _finalize_outcome_stats(value) for key, value in by_kol_bucket.items()}
        by_one_minute_diff_bucket = {
            key: _finalize_outcome_stats(value) for key, value in by_one_minute_diff_bucket.items()
        }
        by_m5_change_bucket = {
            key: _finalize_outcome_stats(value) for key, value in by_m5_change_bucket.items()
        }

        return {
            **summary,
            "by_detector": by_detector,
            "by_market_cap_bucket": by_market_cap_bucket,
            "by_kol_bucket": by_kol_bucket,
            "by_one_minute_diff_bucket": by_one_minute_diff_bucket,
            "by_m5_change_bucket": by_m5_change_bucket,
            "threshold_suggestions": _build_threshold_suggestions(
                by_market_cap_bucket=by_market_cap_bucket,
                by_kol_bucket=by_kol_bucket,
                by_one_minute_diff_bucket=by_one_minute_diff_bucket,
                by_m5_change_bucket=by_m5_change_bucket,
            ),
        }
