from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = Path("dexscreen/output/dexscreen.db")


def _safe_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _iso_utc(ts: Any) -> str | None:
    if ts in (None, ""):
        return None
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def _max_change(row: sqlite3.Row | dict[str, Any]) -> float:
    return max(
        _safe_float(row["price_change_m5_pct"]),
        _safe_float(row["price_change_h1_pct"]),
        _safe_float(row["price_change_h6_pct"]),
    )


def _snapshot_payload(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "seen_at_utc": _iso_utc(row["ts"]),
        "pool_address": row["pool_address"],
        "symbol": row["symbol"],
        "market_cap_usd": _safe_float(row["market_cap_usd"]),
        "liquidity_usd": _safe_float(row["liquidity_usd"]),
        "m5_change_pct": _safe_float(row["price_change_m5_pct"]),
        "h1_change_pct": _safe_float(row["price_change_h1_pct"]),
        "h6_change_pct": _safe_float(row["price_change_h6_pct"]),
        "max_change_pct": _max_change(row),
        "m5_buys": _safe_int(row["tx_buys_m5"]),
        "m5_sells": _safe_int(row["tx_sells_m5"]),
    }


def _alert_payload(row: sqlite3.Row) -> dict[str, Any]:
    payload = json.loads(row["payload_json"] or "{}")
    return {
        "detector": row["detector"],
        "triggered_at_utc": _iso_utc(row["trigger_ts"]),
        "pool_address": row["pool_address"],
        "alert_market_cap_usd": _safe_float(row["alert_market_cap_usd"]),
        "symbol": payload.get("symbol"),
        "holder_count": payload.get("holder_count") or row["outcome_holder_count"],
        "alert_action": payload.get("alert_action"),
        "report_gate_hits": payload.get("report_gate_hits") or [],
        "status_1h": row["status"],
        "success_1h": bool(row["success"] or 0),
        "peak_market_cap_usd_1h": _safe_float(row["peak_market_cap_usd"]),
        "gain_pct_1h": _safe_float(row["gain_pct"]),
        "gold_status_1h": row["gold_dog_status"],
        "status_6h": row["status_6h"],
        "success_6h": bool(row["success_6h"] or 0),
        "peak_market_cap_usd_6h": _safe_float(row["peak_market_cap_usd_6h"]),
        "gain_pct_6h": _safe_float(row["gain_pct_6h"]),
        "gold_status_6h": row["gold_dog_status_6h"],
    }


def _classification(
    *,
    snapshots: list[sqlite3.Row],
    first_enter100: dict[str, Any] | None,
    best_pre100: sqlite3.Row | None,
    first_100pct: sqlite3.Row | None,
    first_100k: sqlite3.Row | None,
) -> str:
    if first_enter100:
        trigger_ts = datetime.fromisoformat(str(first_enter100["triggered_at_utc"])).timestamp()
        if first_100pct is None:
            return "enter100_before_observed_100pct"
        if trigger_ts < int(first_100pct["ts"]):
            return "enter100_before_100pct"
        return "enter100_after_100pct"
    if best_pre100 is not None and (first_100pct is not None or first_100k is not None):
        return "missed_pre100_window"
    if snapshots:
        first = snapshots[0]
        if _safe_float(first["market_cap_usd"]) >= 100_000.0:
            return "source_late_first_seen_after_100k"
        if _max_change(first) >= 100.0:
            return "first_seen_after_100pct"
    if best_pre100 is not None:
        return "pre100_observed_no_100pct_yet"
    return "no_snapshot_history" if not snapshots else "no_pre100_signal"


def audit_token(conn: sqlite3.Connection, token_address: str) -> dict[str, Any]:
    conn.row_factory = sqlite3.Row
    token = str(token_address or "").strip().lower()
    snapshots = conn.execute(
        """
        SELECT pool_address, ts, token_address, symbol, market_cap_usd, liquidity_usd,
               price_change_m5_pct, price_change_h1_pct, price_change_h6_pct,
               tx_buys_m5, tx_sells_m5
        FROM snapshots
        WHERE lower(token_address)=?
        ORDER BY ts ASC
        """,
        (token,),
    ).fetchall()
    alerts = conn.execute(
        """
        SELECT a.detector, a.pool_address, a.token_address, a.trigger_ts,
               a.market_cap_usd AS alert_market_cap_usd, a.payload_json,
               o.status, o.success, o.peak_market_cap_usd, o.gain_pct,
               o.holder_count AS outcome_holder_count, o.gold_dog_status,
               o.status_6h, o.success_6h, o.peak_market_cap_usd_6h,
               o.gain_pct_6h, o.gold_dog_status_6h
        FROM alerts a
        LEFT JOIN alert_outcomes o
          ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE lower(a.token_address)=?
        ORDER BY a.trigger_ts ASC
        """,
        (token,),
    ).fetchall()
    alert_items = [_alert_payload(row) for row in alerts]
    enter100_alerts = [item for item in alert_items if item["detector"] == "ENTER_100"]
    first_enter100 = enter100_alerts[0] if enter100_alerts else None

    first_100pct = next((row for row in snapshots if _max_change(row) >= 100.0), None)
    first_100k = next((row for row in snapshots if _safe_float(row["market_cap_usd"]) >= 100_000.0), None)
    threshold_ts_candidates = [int(row["ts"]) for row in (first_100pct, first_100k) if row is not None]
    first_threshold_ts = min(threshold_ts_candidates) if threshold_ts_candidates else None
    pre100_rows = [
        row
        for row in snapshots
        if 0.0 < _safe_float(row["market_cap_usd"]) < 100_000.0
        and _max_change(row) < 100.0
        and (first_threshold_ts is None or int(row["ts"]) < first_threshold_ts)
    ]
    best_pre100 = max(pre100_rows, key=lambda row: _safe_float(row["market_cap_usd"])) if pre100_rows else None
    max_snapshot_mc = max((_safe_float(row["market_cap_usd"]) for row in snapshots), default=0.0)

    return {
        "token_address": token,
        "debot_url": f"https://app.debot.ai/token/eth/{token}" if token else "",
        "classification": _classification(
            snapshots=snapshots,
            first_enter100=first_enter100,
            best_pre100=best_pre100,
            first_100pct=first_100pct,
            first_100k=first_100k,
        ),
        "first_snapshot": _snapshot_payload(snapshots[0] if snapshots else None),
        "best_pre100_snapshot": _snapshot_payload(best_pre100),
        "first_100pct_snapshot": _snapshot_payload(first_100pct),
        "first_100k_snapshot": _snapshot_payload(first_100k),
        "max_snapshot_market_cap_usd": max_snapshot_mc,
        "first_enter100_alert": first_enter100,
        "enter100_alerts": enter100_alerts,
        "all_alerts": alert_items,
    }


def audit_tokens(db_path: Path, tokens: list[str]) -> list[dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    try:
        return [audit_token(conn, token) for token in tokens]
    finally:
        conn.close()


def _print_human(audits: list[dict[str, Any]]) -> None:
    for item in audits:
        first_alert = item.get("first_enter100_alert") or {}
        best = item.get("best_pre100_snapshot") or {}
        first100 = item.get("first_100pct_snapshot") or {}
        print(f"{item['token_address']} {item['classification']}")
        print(f"  deBot: {item['debot_url']}")
        print(
            "  ENTER_100: "
            f"{first_alert.get('triggered_at_utc') or 'none'} "
            f"alert_mc=${_safe_float(first_alert.get('alert_market_cap_usd')):,.0f} "
            f"peak1h=${_safe_float(first_alert.get('peak_market_cap_usd_1h')):,.0f} "
            f"gold={first_alert.get('gold_status_1h') or ''}"
        )
        print(
            "  best_pre100: "
            f"{best.get('seen_at_utc') or 'none'} "
            f"mc=${_safe_float(best.get('market_cap_usd')):,.0f} "
            f"max_change={_safe_float(best.get('max_change_pct')):.2f}% "
            f"m5={_safe_float(best.get('m5_change_pct')):.2f}% "
            f"buys={_safe_int(best.get('m5_buys'))}"
        )
        print(
            "  first_100pct: "
            f"{first100.get('seen_at_utc') or 'none'} "
            f"mc=${_safe_float(first100.get('market_cap_usd')):,.0f} "
            f"max_change={_safe_float(first100.get('max_change_pct')):.2f}%"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit live Dex gainer coverage for specific ETH tokens.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--token", action="append", default=[], help="Token address to audit; repeatable.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args()
    if not args.token:
        raise SystemExit("--token is required")
    audits = audit_tokens(args.db, args.token)
    if args.json:
        print(json.dumps(audits, ensure_ascii=False, indent=2))
    else:
        _print_human(audits)


if __name__ == "__main__":
    main()
