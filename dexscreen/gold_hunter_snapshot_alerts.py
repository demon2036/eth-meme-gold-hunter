from __future__ import annotations

from typing import Any


MIN_SNAPSHOT_GOLD_PEAK_MC = 100_000.0


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    if value in (None, ""):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _debot_url(token_address: str) -> str:
    return f"https://app.debot.ai/token/eth/{token_address}" if token_address else ""


def _severity(coverage_status: str, gain_x: float, peak_mc: float) -> str:
    if coverage_status == "FN" and (gain_x >= 10.0 or peak_mc >= 250_000.0):
        return "critical"
    if coverage_status == "FN":
        return "high"
    return "medium"


def build_snapshot_gold_alerts(
    achiever_rows: list[dict[str, Any]],
    *,
    min_peak_mc: float = MIN_SNAPSHOT_GOLD_PEAK_MC,
) -> list[dict[str, Any]]:
    by_subject: dict[str, dict[str, Any]] = {}
    for row in achiever_rows:
        if str(row.get("source") or "") != "snapshot_scan":
            continue
        coverage_status = str(row.get("coverage_status") or "")
        if coverage_status == "covered":
            continue
        reference_mc = _safe_float(row.get("reference_mc"))
        peak_mc = max(_safe_float(row.get("peak_mc_1h")), _safe_float(row.get("peak_mc_6h")))
        if reference_mc <= 0 or peak_mc < min_peak_mc:
            continue
        token_address = str(row.get("token_address") or "").lower()
        pair_address = str(row.get("pair_address") or "").lower()
        gain_x = round(peak_mc / reference_mc, 6)
        alert = {
            "alert_type": "SNAPSHOT_GOLD_UNCOVERED",
            "severity": _severity(coverage_status, gain_x, peak_mc),
            "coverage_status": coverage_status,
            "achiever_id": str(row.get("achiever_id") or ""),
            "chain": "ethereum",
            "token_address": token_address,
            "pair_address": pair_address,
            "symbol": str(row.get("symbol") or ""),
            "debot_url": _debot_url(token_address),
            "reference_ts": _safe_int(row.get("reference_ts")),
            "reference_utc": str(row.get("reference_utc") or ""),
            "reference_mc": reference_mc,
            "hit_ts": _safe_int(row.get("hit_ts")),
            "hit_utc": str(row.get("hit_utc") or ""),
            "hit_path": str(row.get("hit_path") or ""),
            "peak_mc_1h": _safe_float(row.get("peak_mc_1h")),
            "peak_mc_6h": _safe_float(row.get("peak_mc_6h")),
            "historical_peak_mc": peak_mc,
            "gain_x": gain_x,
            "gain_pct": round((gain_x - 1.0) * 100.0, 6),
            "covered_by_alert_id": str(row.get("covered_by_alert_id") or ""),
            "source": "snapshot_gold_alert",
            "action_required": "review_gate_and_promote_future_equivalent" if coverage_status == "FN" else "review_late_alert_timing",
        }
        subject = token_address or pair_address or str(row.get("achiever_id") or "")
        previous = by_subject.get(subject)
        if previous is None or _alert_rank(alert) > _alert_rank(previous):
            by_subject[subject] = alert
    return sorted(
        by_subject.values(),
        key=lambda item: (_safe_float(item.get("gain_x")), _safe_float(item.get("historical_peak_mc"))),
        reverse=True,
    )


def _alert_rank(alert: dict[str, Any]) -> tuple[float, float, int]:
    return (
        _safe_float(alert.get("gain_x")),
        _safe_float(alert.get("historical_peak_mc")),
        -_safe_int(alert.get("reference_ts")),
    )
