from __future__ import annotations

import argparse
import json
import os
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dexscreen.gold_hunter_snapshot_alerts import build_snapshot_gold_alerts
from dexscreen.store import DexscreenStore


FORMAL_ALERT_DETECTORS = ("ENTER_100", "ENTER_500")
STRATEGY_VERSION = "gold_hunter_v2026_04_26_persistence_bridge"
MIN_ALERTS_PER_24H = 1
ACHIEVER_SCAN_LOOKBACK_SEC = 21_600


def _utc(ts: int | float | None) -> str:
    value = int(ts or 0)
    return datetime.fromtimestamp(value, UTC).isoformat(timespec="seconds") if value > 0 else ""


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
        return int(value)
    except (TypeError, ValueError):
        return default


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _loads_object(raw: str | None) -> dict[str, Any]:
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    _atomic_write(path, text)


def _append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _persist_goal_ledgers_to_db(
    db_path: Path,
    *,
    candidate_rows: list[dict[str, Any]],
    achiever_rows: list[dict[str, Any]],
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    try:
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS candidates_seen ("
            "candidate_id TEXT PRIMARY KEY, chain TEXT NOT NULL, token_address TEXT, pair_address TEXT, "
            "symbol TEXT, token_name TEXT, seen_ts INTEGER NOT NULL, market_cap_usd REAL, market_cap_source TEXT, "
            "decision TEXT NOT NULL, no_alert_reason TEXT, strategy_version TEXT NOT NULL, "
            "raw_json TEXT NOT NULL DEFAULT '{}'"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS achievers_seen ("
            "achiever_id TEXT PRIMARY KEY, token_address TEXT, pair_address TEXT, symbol TEXT, "
            "reference_ts INTEGER NOT NULL, reference_mc REAL, hit_ts INTEGER, hit_path TEXT NOT NULL, "
            "peak_mc_1h REAL, peak_mc_6h REAL, covered_by_alert_id TEXT, coverage_status TEXT NOT NULL, "
            "data_gap TEXT, source TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}', "
            "current_strategy_status TEXT NOT NULL DEFAULT 'raw_only', actionable INTEGER NOT NULL DEFAULT 1, root_cause TEXT NOT NULL DEFAULT ''"
            ")"
        )
        achiever_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(achievers_seen)").fetchall()}
        if "source" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN source TEXT")
        if "current_strategy_status" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN current_strategy_status TEXT NOT NULL DEFAULT 'raw_only'")
        if "actionable" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN actionable INTEGER NOT NULL DEFAULT 1")
        if "root_cause" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN root_cause TEXT NOT NULL DEFAULT ''")
        for row in candidate_rows:
            subject = str(row.get("pair_address") or row.get("token_address") or "").lower()
            if not subject:
                continue
            candidate_id = f"{subject}:{_safe_int(row.get('seen_ts'))}:{row.get('decision') or ''}"
            conn.execute(
                "INSERT INTO candidates_seen("
                "candidate_id, chain, token_address, pair_address, symbol, token_name, seen_ts, market_cap_usd, "
                "market_cap_source, decision, no_alert_reason, strategy_version, raw_json"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(candidate_id) DO UPDATE SET "
                "chain=excluded.chain, token_address=excluded.token_address, pair_address=excluded.pair_address, "
                "symbol=excluded.symbol, token_name=excluded.token_name, market_cap_usd=excluded.market_cap_usd, "
                "market_cap_source=excluded.market_cap_source, decision=excluded.decision, "
                "no_alert_reason=excluded.no_alert_reason, strategy_version=excluded.strategy_version, raw_json=excluded.raw_json",
                (
                    candidate_id,
                    str(row.get("chain") or "ethereum"),
                    str(row.get("token_address") or "").lower(),
                    str(row.get("pair_address") or "").lower(),
                    str(row.get("symbol") or ""),
                    str(row.get("token_name") or ""),
                    _safe_int(row.get("seen_ts")),
                    _safe_float(row.get("market_cap_usd")),
                    str(row.get("market_cap_source") or ""),
                    str(row.get("decision") or ""),
                    str(row.get("no_alert_reason") or ""),
                    str(row.get("strategy_version") or STRATEGY_VERSION),
                    json.dumps(row, ensure_ascii=False, sort_keys=True),
                ),
            )
        for row in achiever_rows:
            achiever_id = str(row.get("achiever_id") or "")
            if not achiever_id:
                continue
            current_strategy_status = str(row.get("current_strategy_status") or "raw_only")
            actionable = 1 if bool(row.get("actionable", True)) else 0
            root_cause = str(row.get("root_cause") or "")
            raw_row = dict(row)
            existing = conn.execute(
                "SELECT current_strategy_status, actionable, root_cause FROM achievers_seen WHERE achiever_id=?",
                (achiever_id,),
            ).fetchone()
            if existing is not None and current_strategy_status == "raw_only":
                existing_status = str(existing[0] or "raw_only")
                existing_actionable = 1 if existing[1] is None else int(existing[1])
                existing_root_cause = str(existing[2] or "")
                if existing_status != "raw_only" or existing_actionable == 0 or existing_root_cause:
                    current_strategy_status = existing_status
                    actionable = existing_actionable
                    root_cause = existing_root_cause
                    raw_row["current_strategy_status"] = current_strategy_status
                    raw_row["actionable"] = bool(actionable)
                    raw_row["root_cause"] = root_cause
            conn.execute(
                "INSERT INTO achievers_seen("
                "achiever_id, token_address, pair_address, symbol, reference_ts, reference_mc, hit_ts, hit_path, "
                "peak_mc_1h, peak_mc_6h, covered_by_alert_id, coverage_status, data_gap, source, strategy_version, raw_json, "
                "current_strategy_status, actionable, root_cause"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(achiever_id) DO UPDATE SET "
                "token_address=excluded.token_address, pair_address=excluded.pair_address, symbol=excluded.symbol, "
                "reference_mc=excluded.reference_mc, hit_ts=excluded.hit_ts, hit_path=excluded.hit_path, "
                "peak_mc_1h=excluded.peak_mc_1h, peak_mc_6h=excluded.peak_mc_6h, "
                "covered_by_alert_id=excluded.covered_by_alert_id, coverage_status=excluded.coverage_status, "
                "data_gap=excluded.data_gap, source=excluded.source, strategy_version=excluded.strategy_version, raw_json=excluded.raw_json, "
                "current_strategy_status=excluded.current_strategy_status, actionable=excluded.actionable, root_cause=excluded.root_cause",
                (
                    achiever_id,
                    str(row.get("token_address") or "").lower(),
                    str(row.get("pair_address") or "").lower(),
                    str(row.get("symbol") or ""),
                    _safe_int(row.get("reference_ts")),
                    _safe_float(row.get("reference_mc")),
                    _safe_int(row.get("hit_ts")),
                    str(row.get("hit_path") or ""),
                    _safe_float(row.get("peak_mc_1h")),
                    _safe_float(row.get("peak_mc_6h")),
                    str(row.get("covered_by_alert_id") or ""),
                    str(row.get("coverage_status") or ""),
                    str(row.get("data_gap") or ""),
                    str(row.get("source") or ""),
                    str(row.get("strategy_version") or STRATEGY_VERSION),
                    json.dumps(raw_row, ensure_ascii=False, sort_keys=True),
                    current_strategy_status,
                    actionable,
                    root_cause,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _peak_market_cap(conn: sqlite3.Connection, *, pool_address: str, min_ts: int, max_ts: int, fallback: float) -> tuple[float, int]:
    row = conn.execute(
        """
        SELECT ts, market_cap_usd
        FROM snapshots
        WHERE pool_address=? AND ts BETWEEN ? AND ? AND market_cap_usd IS NOT NULL
        ORDER BY market_cap_usd DESC, ts ASC
        LIMIT 1
        """,
        (pool_address.lower(), int(min_ts), int(max_ts)),
    ).fetchone()
    if row is None:
        return fallback, int(min_ts)
    return _safe_float(row["market_cap_usd"], fallback), _safe_int(row["ts"], int(min_ts))


def _gain_pct(*, alert_market_cap: float, peak_market_cap: float) -> float:
    if alert_market_cap <= 0 or peak_market_cap <= 0:
        return 0.0
    return round(((peak_market_cap / alert_market_cap) - 1.0) * 100.0, 6)


def _refresh_formal_alert_outcomes(db_path: Path, *, current_ts: int) -> None:
    if not db_path.exists():
        return
    store = DexscreenStore(db_path)
    try:
        rows = store.db.execute(
            """
            SELECT detector, pool_address, trigger_ts
            FROM alerts
            WHERE detector IN (?, ?)
            ORDER BY trigger_ts ASC
            """,
            FORMAL_ALERT_DETECTORS,
        ).fetchall()
        for row in rows:
            store.refresh_alert_outcome_6h(
                detector=str(row["detector"] or ""),
                pool_address=str(row["pool_address"] or ""),
                trigger_ts=_safe_int(row["trigger_ts"]),
                current_ts=int(current_ts),
            )
    finally:
        store.db.close()


def _alert_rows(db_path: Path, *, current_ts: int) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT detector, pool_address, token_address, trigger_ts, market_cap_usd, payload_json
        FROM alerts
        WHERE detector IN (?, ?)
        ORDER BY trigger_ts ASC, detector ASC, pool_address ASC
        """,
        FORMAL_ALERT_DETECTORS,
    ).fetchall()
    alerts: list[dict[str, Any]] = []
    for row in rows:
        trigger_ts = _safe_int(row["trigger_ts"])
        alert_mc = _safe_float(row["market_cap_usd"])
        pool_address = str(row["pool_address"] or "").lower()
        payload = _loads_object(row["payload_json"])
        peak_1h, peak_1h_ts = _peak_market_cap(
            conn,
            pool_address=pool_address,
            min_ts=trigger_ts,
            max_ts=min(int(current_ts), trigger_ts + 3600),
            fallback=alert_mc,
        )
        peak_6h, peak_6h_ts = _peak_market_cap(
            conn,
            pool_address=pool_address,
            min_ts=trigger_ts,
            max_ts=min(int(current_ts), trigger_ts + 21600),
            fallback=alert_mc,
        )
        gain_1h = _gain_pct(alert_market_cap=alert_mc, peak_market_cap=peak_1h)
        gain_6h = _gain_pct(alert_market_cap=alert_mc, peak_market_cap=peak_6h)
        tp_path = "1h_2x" if gain_1h >= 100.0 else "6h_6x" if gain_6h >= 500.0 else "none"
        is_open = tp_path == "none" and int(current_ts) < trigger_ts + 21600
        result = "OPEN" if is_open else "TP" if tp_path != "none" else "FP"
        holder_count = payload.get("holder_count")
        holder_count_int = _safe_int(holder_count, -1)
        holder_count_payload = None if holder_count_int < 0 else holder_count_int
        historical_peak_mc = max(peak_1h, peak_6h)
        gold_dog = bool(result == "TP" and holder_count_payload is not None and holder_count_payload > 100 and historical_peak_mc > 100_000)
        symbol = str(payload.get("symbol") or "").strip()
        detector = str(row["detector"] or "").strip()
        token_address = str(row["token_address"] or "").lower()
        alert_id = f"{detector}:{pool_address}:{trigger_ts}"
        base = {
            "alert_id": alert_id,
            "detector": "model_self_optimizing_gold_hunter",
            "source_detector": detector,
            "chain": "ethereum",
            "token_address": token_address,
            "pair_address": pool_address,
            "symbol": symbol,
            "token_name": payload.get("token_name") or payload.get("name") or symbol,
            "T_seen": _safe_int(payload.get("T_seen") or payload.get("seen_ts") or trigger_ts),
            "T_seen_utc": _utc(payload.get("T_seen") or payload.get("seen_ts") or trigger_ts),
            "T_alert": trigger_ts,
            "T_alert_utc": _utc(trigger_ts),
            "MC_at_alert": alert_mc,
            "price_usd_at_alert": _safe_float(payload.get("price_usd_at_alert") or payload.get("price_usd")),
            "strategy_version": STRATEGY_VERSION,
            "decision": detector,
            "decision_reason": payload.get("decision_reason") or payload.get("reason") or "formal ENTER alert recorded in SQLite alerts",
            "features_snapshot": payload,
            "raw_context_snapshot": payload.get("raw_context_snapshot") or payload,
            "peak_mc_1h": peak_1h,
            "peak_mc_1h_ts": peak_1h_ts,
            "peak_mc_1h_utc": _utc(peak_1h_ts),
            "peak_mc_6h": peak_6h,
            "peak_mc_6h_ts": peak_6h_ts,
            "peak_mc_6h_utc": _utc(peak_6h_ts),
            "gain_1h_pct": gain_1h,
            "gain_6h_pct": gain_6h,
            "holder_count": holder_count_payload,
            "historical_peak_mc": historical_peak_mc,
            "gold_dog": gold_dog,
        }
        if result == "OPEN":
            base["status"] = "pending_6h"
            base["next_settlement_due_ts"] = trigger_ts + 21600
            base["next_settlement_due_utc"] = _utc(trigger_ts + 21600)
        else:
            base["result"] = result
            base["tp_path"] = tp_path
            base["features_at_alert"] = payload
            base["lesson"] = (
                "price TP reached from true MC@alert; keep evaluating gold holder/peak quality"
                if result == "TP"
                else "formal alert did not reach 1h 2x or 6h 6x from true MC@alert"
            )
        alerts.append(base)
    conn.close()
    return alerts


def _candidate_decision(row: dict[str, Any]) -> str:
    action = str(row.get("alert_action") or row.get("report_gate_source") or "").upper()
    hits = {str(item).upper() for item in row.get("report_gate_hits") or []}
    if action in FORMAL_ALERT_DETECTORS or hits.intersection(FORMAL_ALERT_DETECTORS):
        return "ALERT"
    if "SHADOW" in action or any("SHADOW" in item for item in hits):
        return "SHADOW"
    if "WATCH" in action or any("WATCH" in item for item in hits):
        return "WATCH"
    if row.get("report_eligible") or row.get("alert_eligible"):
        return "WATCH"
    return "REJECT"


def _candidate_no_alert_reason(row: dict[str, Any], decision: str) -> str:
    if decision == "ALERT":
        return "formal alert eligible at this tick"
    blockers = [str(item) for item in row.get("enter_100_blockers") or [] if str(item)]
    if blockers:
        return ";".join(blockers)
    source = str(row.get("report_gate_source") or "").strip()
    return source or "no formal ENTER gate hit"


def _candidate_records(live_state: dict[str, Any], *, current_ts: int) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in live_state.get("board") or []:
        if not isinstance(row, dict):
            continue
        token_address = str(row.get("token_address") or "").lower()
        pair_address = str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").lower()
        if not token_address and not pair_address:
            continue
        decision = _candidate_decision(row)
        market_cap = row.get("market_cap_usd")
        mc_source = "marketCap"
        if market_cap in (None, "") and row.get("fdv_usd") not in (None, ""):
            market_cap = row.get("fdv_usd")
            mc_source = "fdv_fallback"
        records.append(
            {
                "chain": "ethereum",
                "token_address": token_address,
                "pair_address": pair_address,
                "symbol": row.get("symbol") or "",
                "token_name": row.get("name") or row.get("token_name") or row.get("symbol") or "",
                "seen_ts": int(current_ts),
                "seen_utc": _utc(current_ts),
                "market_cap_usd": _safe_float(market_cap),
                "market_cap_source": mc_source,
                "price_usd": _safe_float(row.get("price_usd") or row.get("current_price_usd")),
                "liquidity_usd": _safe_float(row.get("liquidity_usd")),
                "m5_change_pct": _safe_float(row.get("m5_change_pct")),
                "h1_change_pct": _safe_float(row.get("h1_change_pct")),
                "h6_change_pct": _safe_float(row.get("h6_change_pct")),
                "one_minute_diff_pct": _safe_float(row.get("one_minute_diff_pct")),
                "m5_buys": _safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
                "holder_count": row.get("holder_count"),
                "source_tags": list(row.get("source_tags") or []),
                "primary_source": row.get("primary_source"),
                "latest_event_type": row.get("latest_event_type"),
                "report_gate_hits": list(row.get("report_gate_hits") or []),
                "report_gate_source": row.get("report_gate_source"),
                "forward_audit_action": row.get("forward_audit_action"),
                "debot_url": row.get("debot_url"),
                "decision": decision,
                "no_alert_reason": _candidate_no_alert_reason(row, decision),
                "strategy_version": STRATEGY_VERSION,
                "model_judgment_summary": row.get("report_gate_source") or "",
                "raw_context_snapshot": row,
            }
        )
    return records


def _existing_jsonl_ids(path: Path, key: str) -> set[str]:
    if not path.exists():
        return set()
    ids: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        value = item.get(key)
        if value:
            ids.add(str(value))
    return ids


def _read_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _merge_jsonl_rows_by_id(path: Path, rows: list[dict[str, Any]], *, key: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for row in _read_jsonl_rows(path):
        row_id = str(row.get(key) or "")
        if row_id:
            merged[row_id] = row
    for row in rows:
        row_id = str(row.get(key) or "")
        if row_id:
            merged[row_id] = {**merged.get(row_id, {}), **row}
    return sorted(
        merged.values(),
        key=lambda item: (_safe_int(item.get("reference_ts")), str(item.get(key) or "")),
    )


def _merge_fn_rows_by_id(path: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for row in _read_jsonl_rows(path):
        row_id = str(row.get("fn_id") or "")
        if row_id:
            merged[row_id] = row
    for row in rows:
        row_id = str(row.get("fn_id") or "")
        if row_id:
            merged[row_id] = {**merged.get(row_id, {}), **row}
    return sorted(
        merged.values(),
        key=lambda item: (_safe_int(item.get("best_possible_alert_ts")), str(item.get("fn_id") or "")),
    )


def _recall_miss_reaches_formal_tp_multiple(miss: dict[str, Any]) -> bool:
    possible_mc = _safe_float(
        miss.get("MC_at_possible_alert")
        or miss.get("first_snapshot_market_cap_usd")
        or miss.get("reference_market_cap_usd")
    )
    future_peak_mc = _safe_float(miss.get("future_peak_mc") or miss.get("reference_market_cap_usd") or miss.get("peak_mc"))
    return possible_mc > 0 and future_peak_mc / possible_mc >= 2.0


def _live_fn_counterfactual_index(live_state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    counterfactual = (
        live_state.get("live_gainer_recall_counterfactual")
        if isinstance(live_state.get("live_gainer_recall_counterfactual"), dict)
        else {}
    )
    if not counterfactual or not bool(counterfactual.get("ok")):
        return {}
    index: dict[str, dict[str, Any]] = {}
    for row in counterfactual.get("counterfactual_fixed") or []:
        if not isinstance(row, dict):
            continue
        token_address = str(row.get("token_address") or "").lower()
        if not token_address:
            continue
        index[token_address] = {
            "current_strategy_status": "rescued",
            "actionable": False,
            "root_cause": "current_strategy_rescued",
            **row,
        }
    for row in counterfactual.get("still_open") or []:
        if not isinstance(row, dict):
            continue
        token_address = str(row.get("token_address") or "").lower()
        if not token_address:
            continue
        index[token_address] = {
            "current_strategy_status": "still_open",
            "actionable": bool(row.get("actionable", True)),
            "root_cause": str(row.get("root_cause") or ""),
            **row,
        }
    return index


def _fn_records(live_state: dict[str, Any]) -> list[dict[str, Any]]:
    recall = live_state.get("live_gainer_recall") if isinstance(live_state.get("live_gainer_recall"), dict) else {}
    counterfactual_index = _live_fn_counterfactual_index(live_state)
    records: list[dict[str, Any]] = []
    for miss in recall.get("misses") or []:
        if not isinstance(miss, dict):
            continue
        if not _recall_miss_reaches_formal_tp_multiple(miss):
            continue
        token_address = str(miss.get("token_address") or "").lower()
        counterfactual = counterfactual_index.get(token_address) or {}
        current_strategy_status = str(counterfactual.get("current_strategy_status") or "raw_only")
        actionable = bool(counterfactual.get("actionable", True))
        root_cause = str(counterfactual.get("root_cause") or "")
        best_ts = _safe_int(
            miss.get("best_possible_alert_ts")
            or miss.get("first_100pct_ts")
            or miss.get("first_100k_ts")
            or miss.get("reference_peak_ts")
            or miss.get("first_snapshot_ts")
        )
        fn_id = f"{token_address}:{best_ts}:1h_2x_or_6h_6x"
        if current_strategy_status == "rescued":
            strategy_fix = "Historical raw recall miss is already rescued by the current strategy; do not widen ENTER gates from this case."
        elif not actionable:
            strategy_fix = "Current strategy still misses this case but classifies it as unactionable; improve source timing/coverage instead of widening ENTER gates."
        else:
            strategy_fix = "Review missed_pre100_window features and decide whether an ENTER_100 expansion or WATCH-to-ENTER escalation is justified."
        records.append(
            {
                "fn_id": fn_id,
                "token_address": token_address,
                "pair_address": str(miss.get("pair_address") or "").lower(),
                "symbol": miss.get("symbol") or "",
                "T_seen": _safe_int(miss.get("first_snapshot_ts") or best_ts),
                "T_seen_utc": _utc(miss.get("first_snapshot_ts") or best_ts),
                "best_possible_alert_ts": best_ts,
                "best_possible_alert_utc": _utc(best_ts),
                "MC_at_possible_alert": _safe_float(
                    miss.get("MC_at_possible_alert")
                    or miss.get("first_snapshot_market_cap_usd")
                    or miss.get("reference_market_cap_usd")
                ),
                "future_peak_mc": _safe_float(miss.get("future_peak_mc") or miss.get("reference_market_cap_usd") or miss.get("peak_mc")),
                "would_have_hit": "1h_2x_or_6h_6x",
                "features_then": miss,
                "why_not_alerted": miss.get("reason") or miss.get("status") or "no formal alert before reference peak",
                "strategy_fix": strategy_fix,
                "current_strategy_status": current_strategy_status,
                "actionable": actionable,
                "root_cause": root_cause,
            }
        )
    return records


def _achiever_records(alerts: list[dict[str, Any]], fn_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for alert in alerts:
        if alert.get("result") != "TP":
            continue
        hit_path = str(alert.get("tp_path") or "1h_2x")
        pair_address = str(alert.get("pair_address") or "").lower()
        reference_ts = _safe_int(alert.get("T_alert"))
        hit_ts = _safe_int(alert.get("peak_mc_1h_ts") if hit_path == "1h_2x" else alert.get("peak_mc_6h_ts"))
        records.append(
            {
                "achiever_id": f"{hit_path}:{pair_address}:{reference_ts}",
                "token_address": str(alert.get("token_address") or "").lower(),
                "pair_address": pair_address,
                "symbol": alert.get("symbol") or "",
                "reference_ts": reference_ts,
                "reference_utc": _utc(reference_ts),
                "reference_mc": _safe_float(alert.get("MC_at_alert")),
                "hit_ts": hit_ts,
                "hit_utc": _utc(hit_ts),
                "hit_path": hit_path,
                "peak_mc_1h": _safe_float(alert.get("peak_mc_1h")),
                "peak_mc_6h": _safe_float(alert.get("peak_mc_6h")),
                "covered_by_alert_id": alert.get("alert_id") or "",
                "coverage_status": "covered",
                "data_gap": "",
                "strategy_version": STRATEGY_VERSION,
                "source": "settled_formal_alert",
            }
        )
    for fn in fn_rows:
        features = fn.get("features_then") if isinstance(fn.get("features_then"), dict) else {}
        pair_address = str(fn.get("pair_address") or features.get("pair_address") or "").lower()
        reference_ts = _safe_int(fn.get("best_possible_alert_ts") or fn.get("T_seen"))
        future_peak = _safe_float(fn.get("future_peak_mc"))
        records.append(
            {
                "achiever_id": f"1h_2x:{pair_address or fn.get('token_address')}:{reference_ts}",
                "token_address": str(fn.get("token_address") or "").lower(),
                "pair_address": pair_address,
                "symbol": fn.get("symbol") or "",
                "reference_ts": reference_ts,
                "reference_utc": _utc(reference_ts),
                "reference_mc": _safe_float(fn.get("MC_at_possible_alert")),
                "hit_ts": _safe_int(features.get("reference_peak_ts") or features.get("first_100pct_ts") or reference_ts),
                "hit_utc": _utc(features.get("reference_peak_ts") or features.get("first_100pct_ts") or reference_ts),
                "hit_path": "1h_2x",
                "peak_mc_1h": future_peak,
                "peak_mc_6h": 0.0,
                "covered_by_alert_id": "",
                "coverage_status": "FN",
                "data_gap": "",
                "strategy_version": STRATEGY_VERSION,
                "source": "live_gainer_recall_miss",
                "current_strategy_status": str(fn.get("current_strategy_status") or "raw_only"),
                "actionable": bool(fn.get("actionable", True)),
                "root_cause": str(fn.get("root_cause") or ""),
            }
        )
    return records


def _snapshot_achiever_records(db_path: Path, *, current_ts: int, alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT pool_address, ts, token_address, symbol, market_cap_usd, raw_json
            FROM snapshots
            WHERE ts BETWEEN ? AND ? AND market_cap_usd IS NOT NULL AND market_cap_usd > 0
            ORDER BY pool_address ASC, ts ASC
            """,
            (int(current_ts) - ACHIEVER_SCAN_LOOKBACK_SEC, int(current_ts)),
        ).fetchall()
    finally:
        conn.close()

    alerts_by_pair: dict[str, list[dict[str, Any]]] = {}
    for alert in alerts:
        alerts_by_pair.setdefault(str(alert.get("pair_address") or "").lower(), []).append(alert)

    by_pair: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        by_pair.setdefault(str(row["pool_address"] or "").lower(), []).append(row)

    records: list[dict[str, Any]] = []
    emitted: set[tuple[str, str]] = set()
    for pair_address, pair_rows in by_pair.items():
        for ref in pair_rows:
            reference_ts = _safe_int(ref["ts"])
            reference_mc = _safe_float(ref["market_cap_usd"])
            if reference_ts <= 0 or reference_mc <= 0:
                continue
            future_1h = [
                row for row in pair_rows if reference_ts <= _safe_int(row["ts"]) <= min(int(current_ts), reference_ts + 3_600)
            ]
            future_6h = [
                row for row in pair_rows if reference_ts <= _safe_int(row["ts"]) <= min(int(current_ts), reference_ts + 21_600)
            ]
            peak_1h_row = max(future_1h, key=lambda item: _safe_float(item["market_cap_usd"]), default=ref)
            peak_6h_row = max(future_6h, key=lambda item: _safe_float(item["market_cap_usd"]), default=ref)
            peak_1h = _safe_float(peak_1h_row["market_cap_usd"])
            peak_6h = _safe_float(peak_6h_row["market_cap_usd"])
            if peak_1h >= reference_mc * 2.0:
                hit_path = "1h_2x"
                hit_row = peak_1h_row
            elif peak_6h >= reference_mc * 6.0:
                hit_path = "6h_6x"
                hit_row = peak_6h_row
            else:
                continue
            if (pair_address, hit_path) in emitted:
                continue
            emitted.add((pair_address, hit_path))

            coverage_status = "FN"
            covered_by_alert_id = ""
            pair_alerts = alerts_by_pair.get(pair_address) or []
            covering_alert = next(
                (
                    alert
                    for alert in pair_alerts
                    if _safe_int(alert.get("T_alert")) <= _safe_int(hit_row["ts"]) and alert.get("result") == "TP"
                ),
                None,
            )
            late_alert = next(
                (
                    alert
                    for alert in pair_alerts
                    if _safe_int(alert.get("T_alert")) > reference_ts and _safe_int(alert.get("T_alert")) <= _safe_int(hit_row["ts"])
                ),
                None,
            )
            if covering_alert is not None:
                coverage_status = "covered"
                covered_by_alert_id = str(covering_alert.get("alert_id") or "")
            elif late_alert is not None:
                coverage_status = "late"
                covered_by_alert_id = str(late_alert.get("alert_id") or "")

            records.append(
                {
                    "achiever_id": f"{hit_path}:{pair_address}:{reference_ts}",
                    "token_address": str(ref["token_address"] or "").lower(),
                    "pair_address": pair_address,
                    "symbol": ref["symbol"] or "",
                    "reference_ts": reference_ts,
                    "reference_utc": _utc(reference_ts),
                    "reference_mc": reference_mc,
                    "hit_ts": _safe_int(hit_row["ts"]),
                    "hit_utc": _utc(hit_row["ts"]),
                    "hit_path": hit_path,
                    "peak_mc_1h": peak_1h,
                    "peak_mc_6h": peak_6h,
                    "covered_by_alert_id": covered_by_alert_id,
                    "coverage_status": coverage_status,
                    "data_gap": "",
                    "strategy_version": STRATEGY_VERSION,
                    "source": "snapshot_scan",
                }
            )
    return records


def _count_recent_candidates(path: Path, *, current_ts: int) -> int:
    if not path.exists():
        return 0
    cutoff = int(current_ts) - 86_400
    count = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if _safe_int(item.get("seen_ts")) >= cutoff:
            count += 1
    return count


def _alerts_last_24h(alerts: list[dict[str, Any]], *, current_ts: int) -> int:
    cutoff = int(current_ts) - 86_400
    return sum(1 for alert in alerts if _safe_int(alert.get("T_alert")) >= cutoff)


def _strategy_markdown(*, metrics: dict[str, Any], live_state: dict[str, Any]) -> str:
    strict = live_state.get("strict_outcomes") if isinstance(live_state.get("strict_outcomes"), dict) else {}
    return f"""# ETH-only DEX Meme 金狗猎手 Strategy

strategy_version: `{STRATEGY_VERSION}`
updated_utc: `{_utc(metrics.get("last_tick_ts"))}`
min_alerts_per_24h: `{MIN_ALERTS_PER_24H}`

## 当前正式报警原则
- 正式 precision 只统计 `ENTER_100` / `ENTER_500`，chain 固定为 `ethereum`。
- `ENTER_100` 从真实 `MC@T_alert` 起看 1h 2x；`ENTER_500` / 6h 质量观察从真实 `MC@T_alert` 起看 6h 6x。
- 结算优先使用真实 `marketCap`；仅候选观察中允许带 `fdv_fallback` 标记。

## 当前拒绝原则
- 非 ETH、无 pair/token、无 marketCap/fdv、低流动性、买盘不足、过高 MC、holder 质量不足或已明显 late 的样本不进入正式报警。
- `WATCH` / `SHADOW` / late review 只用于学习，不计入正式 precision。

## WATCH / SHADOW 处理
- `WATCH` 记录接近金狗或需要叙事确认的样本。
- `SHADOW` 记录强动量但未满足 ENTER 的样本，用于 FN/late 反向审计。
- 每 tick 的可见 board 全部追加到 `candidates_seen.jsonl`，即使不报警也保留原始上下文。

## snapshot gold 强告警队列
- 当前 snapshot_gold_alerts_count={metrics["snapshot_gold_alerts_count"]}; snapshot_gold_uncovered_count={metrics["snapshot_gold_uncovered_count"]}.
- `snapshot_gold_alerts.jsonl` 是 token 级去重的处理队列；它暴露已确认 FN/late 金狗，但不计入正式 precision。
- 对未来同类样本，优先检查 continuation gate 与 PRE_HOLDER follow-up 是否应该更早升级为 `ENTER_100`。

## precision 与 recall 平衡
- 目标是最大化 `gold_precision`，但 `min_alerts_per_24h` 不能为 0。
- 若 `alerts_last_24h < min_alerts_per_24h`，下一步优先审计是否过严，而不是用少报刷 precision。

## 最近 TP 教训
- price TP 必须从真实报警 MC 计算；当前 settled_tp={metrics["settled_tp"]}, price_precision={metrics["price_precision"]}.

## 最近 FP 教训
- FP 主要来自报警后 1h/6h 没有继续扩张；当前 settled_fp={metrics["settled_fp"]}.

## 最近 FN 教训
- 当前 fn_count={metrics["fn_count"]}; raw_recall_fn_count={metrics.get("fn_count_raw_recall", metrics["fn_count"])}, rescued_by_current_strategy={metrics.get("fn_count_rescued_by_current_strategy", 0)}, actionable_live_fn_count={metrics.get("fn_count_actionable_live", metrics["fn_count"])}, unactionable_live_fn_count={metrics.get("fn_count_unactionable_live", 0)}。继续关注 missed_pre100_window 形态，尤其是先低 holder 后快速破 100k 的样本。
- 已确认 snapshot gold FN 必须进入强告警队列，并反推正式 gate；不要只把它留在 achievers_seen 里。

## 最近 late alert 教训
- 当前 late_alert_count={metrics["late_alert_count"]}; late-gold 样本说明高 MC 后确认会牺牲可交易空间。
- continuation gate 只允许 ETH dex_rank_h1/h6 + holder>100 + 足够 liquidity + 仍可交易 MC 的强 h1/h6 延续，不能全局删除 anti-chase。

## 下一步要探索的问题
- 现有 live strict hit_rate={strict.get("hit_rate_pct", 0)}%, gold_dog_hit_rate={strict.get("gold_dog_hit_rate_pct", 0)}%；下一步优先减少 late gold watch 和 missed_pre100_window。

## 回滚条件
- 如果放宽后的正式报警在完成窗口中连续增加 FP 且没有减少 FN / late_alert，则回滚到上一版阈值，仅保留 WATCH/SHADOW 留痕。
"""


def _append_strategy_changelog(path: Path, *, metrics: dict[str, Any], live_state: dict[str, Any]) -> None:
    late_rows = [row for row in live_state.get("late_gold_watch") or [] if isinstance(row, dict)]
    blockers = sorted(
        {
            str(blocker)
            for row in late_rows
            for blocker in (row.get("enter_100_blockers") or [])
            if str(blocker)
        }
    )
    evidence = (
        f"formal_alerts={metrics['total_formal_alerts']}, open={metrics['open_alerts']}, "
        f"TP={metrics['settled_tp']}, FP={metrics['settled_fp']}, FN={metrics['fn_count']}, "
        f"late={metrics['late_alert_count']}, candidates_seen_last_24h={metrics['candidates_seen_last_24h']}"
    )
    entry = f"""
## {_utc(metrics.get("last_tick_ts"))} strategy update
- evidence: {evidence}; late_blockers={blockers or []}
- changed: persisted canonical `gold_hunter` ledgers for this tick; no threshold change unless new TP/FP/FN/late evidence justifies it.
- why: stateless future ticks need state, candidates, formal alerts, FN review, metrics, and strategy memory without relying on ad-hoc live_state parsing.
- expected effect: fewer lost FN clues and cleaner precision/gold_precision accounting for formal ETH-only alerts.
- rollback condition: if this export causes monitor instability or duplicates non-tick state, disable the bridge and keep the live monitor's older JSON/SQLite outputs as the temporary source of truth.
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(entry.lstrip())


def export_gold_hunter_state(
    live_state: dict[str, Any],
    *,
    db_path: str | Path,
    output_dir: str | Path,
    current_ts: int | None = None,
) -> dict[str, Any]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    previous_state = _load_json(output / "state.json")
    previous_tick_ts = _safe_int(previous_state.get("last_tick_ts"))
    requested_now = int(current_ts or live_state.get("last_refresh_at") or time.time())
    now = max(requested_now, previous_tick_ts)
    db = Path(db_path)
    _refresh_formal_alert_outcomes(db, current_ts=now)
    alerts = _alert_rows(db, current_ts=now)
    open_alerts = [row for row in alerts if row.get("status") == "pending_6h"]
    settled_alerts = [row for row in alerts if row.get("result") in {"TP", "FP"}]
    candidate_rows = _candidate_records(live_state, current_ts=now)
    fn_rows = _fn_records(live_state)
    existing_fn_ids = _existing_jsonl_ids(output / "fn_review.jsonl", "fn_id")
    new_fn_rows = [row for row in fn_rows if str(row.get("fn_id") or "") not in existing_fn_ids]
    merged_fn_rows = _merge_fn_rows_by_id(output / "fn_review.jsonl", fn_rows)
    achiever_rows = _merge_jsonl_rows_by_id(
        output / "achievers_seen.jsonl",
        _snapshot_achiever_records(db, current_ts=now, alerts=alerts) + _achiever_records(alerts, fn_rows),
        key="achiever_id",
    )

    is_new_tick = previous_tick_ts != now
    candidate_rows_to_append = candidate_rows if is_new_tick else []
    candidates_recent_before = _count_recent_candidates(output / "candidates_seen.jsonl", current_ts=now)
    completed = len(settled_alerts)
    settled_tp = sum(1 for row in settled_alerts if row.get("result") == "TP")
    settled_fp = sum(1 for row in settled_alerts if row.get("result") == "FP")
    gold_dog_tp = sum(1 for row in settled_alerts if row.get("gold_dog") is True)
    achievers_covered = sum(1 for row in achiever_rows if row.get("coverage_status") == "covered")
    achiever_fn_count = sum(1 for row in achiever_rows if row.get("coverage_status") == "FN")
    achiever_late_count = sum(1 for row in achiever_rows if row.get("coverage_status") == "late")
    snapshot_gold_alerts = build_snapshot_gold_alerts(achiever_rows)
    has_current_strategy_fn_annotations = any(str(row.get("current_strategy_status") or "") != "raw_only" for row in fn_rows)
    actionable_live_fn_count = sum(
        1
        for row in fn_rows
        if str(row.get("current_strategy_status") or "") == "still_open" and bool(row.get("actionable", True))
    )
    unactionable_live_fn_count = sum(
        1
        for row in fn_rows
        if str(row.get("current_strategy_status") or "") == "still_open" and not bool(row.get("actionable", True))
    )
    rescued_live_fn_count = sum(
        1 for row in fn_rows if str(row.get("current_strategy_status") or "") == "rescued"
    )
    metrics = {
        "last_tick_ts": now,
        "last_tick_utc": _utc(now),
        "total_formal_alerts": len(alerts),
        "open_alerts": len(open_alerts),
        "settled_tp": settled_tp,
        "settled_fp": settled_fp,
        "price_precision": round(settled_tp / completed, 6) if completed else 0.0,
        "gold_dog_tp": gold_dog_tp,
        "gold_precision": round(gold_dog_tp / completed, 6) if completed else 0.0,
        "fn_count": max(len(fn_rows), achiever_fn_count),
        "fn_count_raw_recall": len(fn_rows),
        "fn_count_actionable_live": actionable_live_fn_count if has_current_strategy_fn_annotations else len(fn_rows),
        "fn_count_unactionable_live": unactionable_live_fn_count,
        "fn_count_rescued_by_current_strategy": rescued_live_fn_count,
        "late_alert_count": max(len(live_state.get("late_gold_watch") or []), achiever_late_count),
        "achievers_seen_count": len(achiever_rows),
        "achievers_covered_count": achievers_covered,
        "achiever_coverage_rate": round(achievers_covered / len(achiever_rows), 6) if achiever_rows else 0.0,
        "snapshot_gold_alerts_count": len(snapshot_gold_alerts),
        "snapshot_gold_uncovered_count": len(snapshot_gold_alerts),
        "alerts_last_24h": _alerts_last_24h(alerts, current_ts=now),
        "candidates_seen_last_24h": candidates_recent_before + len(candidate_rows_to_append),
        "min_alerts_per_24h": MIN_ALERTS_PER_24H,
        "strategy_version": STRATEGY_VERSION,
    }
    state = {
        "last_tick_ts": now,
        "last_tick_utc": _utc(now),
        "tick_count": _safe_int(previous_state.get("tick_count")) + (1 if is_new_tick else 0),
        "strategy_version": STRATEGY_VERSION,
        "open_alerts": len(open_alerts),
        "pending_candidates": len(candidate_rows),
        "last_error": str(live_state.get("last_error") or ""),
        "next_tick_due_ts": _safe_int(live_state.get("next_refresh_at")) or now + _safe_int(live_state.get("scan_interval_sec"), 60),
        "next_tick_due_utc": _utc(_safe_int(live_state.get("next_refresh_at")) or now + _safe_int(live_state.get("scan_interval_sec"), 60)),
        "runtime_status": live_state.get("runtime_status") or "",
        "source_db_path": str(db),
    }

    _persist_goal_ledgers_to_db(db, candidate_rows=candidate_rows_to_append, achiever_rows=achiever_rows)
    _write_json(output / "state.json", state)
    _write_json(output / "metrics.json", metrics)
    _write_jsonl(output / "alerts_open.jsonl", open_alerts)
    _write_jsonl(output / "alerts_settled.jsonl", settled_alerts)
    _write_jsonl(output / "achievers_seen.jsonl", achiever_rows)
    _write_jsonl(output / "snapshot_gold_alerts.jsonl", snapshot_gold_alerts)
    _append_jsonl(output / "candidates_seen.jsonl", candidate_rows_to_append)
    _write_jsonl(output / "fn_review.jsonl", merged_fn_rows)
    _atomic_write(output / "strategy.md", _strategy_markdown(metrics=metrics, live_state=live_state))
    if is_new_tick:
        _append_strategy_changelog(output / "strategy_changelog.md", metrics=metrics, live_state=live_state)
    return {
        "ok": True,
        "output_dir": str(output),
        "strategy_version": STRATEGY_VERSION,
        "formal_alerts": len(alerts),
        "open_alerts": len(open_alerts),
        "settled_alerts": len(settled_alerts),
        "achievers_seen": len(achiever_rows),
        "candidate_rows_appended": len(candidate_rows_to_append),
        "fn_rows_appended": len(new_fn_rows),
    }


def _run_once(args: argparse.Namespace) -> dict[str, Any]:
    live_state_path = Path(args.live_state)
    live_state = _load_json(live_state_path)
    if not live_state:
        raise SystemExit(f"empty_or_invalid_live_state: {live_state_path}")
    return export_gold_hunter_state(
        live_state,
        db_path=Path(args.db),
        output_dir=Path(args.output_dir),
        current_ts=int(args.current_ts) if args.current_ts else None,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export live ETH gold-hunter state into goal.md ledgers.")
    parser.add_argument("--live-state", default="dexscreen/output/live_state.json")
    parser.add_argument("--db", default="dexscreen/output/dexscreen.db")
    parser.add_argument("--output-dir", default="dexscreen/output/gold_hunter")
    parser.add_argument("--current-ts", type=int, default=0)
    parser.add_argument("--interval-sec", type=int, default=0)
    parser.add_argument("--duration-sec", type=int, default=0)
    args = parser.parse_args(argv)
    if args.interval_sec <= 0:
        print(json.dumps(_run_once(args), ensure_ascii=False, indent=2))
        return
    deadline = time.time() + int(args.duration_sec) if args.duration_sec > 0 else None
    while deadline is None or time.time() < deadline:
        started = time.time()
        try:
            result = _run_once(args)
            print(json.dumps({"ts": _utc(time.time()), **result}, ensure_ascii=False), flush=True)
        except Exception as exc:  # pragma: no cover - runtime guard for detached refresher
            print(json.dumps({"ts": _utc(time.time()), "ok": False, "error": str(exc)}, ensure_ascii=False), flush=True)
        sleep_for = max(1, int(args.interval_sec) - int(time.time() - started))
        time.sleep(sleep_for)


if __name__ == "__main__":
    main()
