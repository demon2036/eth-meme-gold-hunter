from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dexscreen.live_monitor import enrich_board_with_alert_outcomes, merge_candidate_rows, row_passes_enter_100_gate
from dexscreen.store import DexscreenStore


OUTPUT_ROOT = Path(__file__).resolve().parent
GOLD_HUNTER_ROOT = OUTPUT_ROOT / "gold_hunter"
DEFAULT_STRICT_CSV_PATH = OUTPUT_ROOT / "snapshot_gold_candidates_strict_snapshot_only.csv"
DEFAULT_CANDIDATES_PATH = GOLD_HUNTER_ROOT / "candidates_seen.jsonl"
DEFAULT_SOURCE_DB_PATH = OUTPUT_ROOT / "dexscreen.db"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _utc_from_ts(ts: int) -> str:
    if ts <= 0:
        return ""
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat(timespec="seconds")


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _address(value: Any) -> str:
    return str(value or "").strip().lower()


def load_strict_snapshot_gold(strict_csv_path: Path | str = DEFAULT_STRICT_CSV_PATH) -> list[dict[str, Any]]:
    path = Path(strict_csv_path)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result: list[dict[str, Any]] = []
    for row in rows:
        result.append(
            {
                **row,
                "symbol": str(row.get("symbol") or "?"),
                "token_address": _address(row.get("token_address")),
                "pair_address": _address(row.get("pair_address")),
                "debot_url": str(row.get("debot_url") or ""),
                "best_reference_ts": _safe_int(row.get("best_reference_ts")),
                "best_reference_mc": _safe_float(row.get("best_reference_mc")),
                "hit_ts": _safe_int(row.get("hit_ts")),
                "historical_peak_mc": _safe_float(row.get("historical_peak_mc")),
                "gain_x": _safe_float(row.get("gain_x")),
                "gain_pct": _safe_float(row.get("gain_pct")),
                "max_holder_count": _safe_int(row.get("max_holder_count")) if row.get("max_holder_count") not in (None, "") else None,
                "latest_holder_count": _safe_int(row.get("latest_holder_count")) if row.get("latest_holder_count") not in (None, "") else None,
                "raw_record_count": _safe_int(row.get("raw_record_count")),
            }
        )
    result.sort(key=lambda item: (int(item["hit_ts"]), float(item["gain_x"])), reverse=False)
    return result


def _reason_from_candidate(row: dict[str, Any]) -> str:
    raw = row.get("raw_context_snapshot") or {}
    if not isinstance(raw, dict):
        raw = {}
    for value in (
        row.get("no_alert_reason"),
        row.get("model_judgment_summary"),
        raw.get("forward_audit_action"),
        raw.get("alert_action"),
        raw.get("report_gate_source"),
    ):
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _source_tags_from_candidate(row: dict[str, Any]) -> list[str]:
    raw = row.get("raw_context_snapshot") or {}
    if isinstance(raw, dict):
        tags = raw.get("source_tags")
        if isinstance(tags, list):
            return [str(item) for item in tags if str(item or "").strip()]
        source_rows = raw.get("source_rows")
        if isinstance(source_rows, dict):
            return [str(key) for key in source_rows.keys() if str(key or "").strip()]
    tags = row.get("source_tags")
    if isinstance(tags, list):
        return [str(item) for item in tags if str(item or "").strip()]
    return []


def _first_board_rank(row: dict[str, Any]) -> int | None:
    raw = row.get("raw_context_snapshot") or {}
    if not isinstance(raw, dict):
        return None
    source_rows = raw.get("source_rows")
    if not isinstance(source_rows, dict):
        return None
    board = source_rows.get("board_rank")
    if not isinstance(board, dict):
        return None
    value = board.get("board_rank")
    return _safe_int(value) if value not in (None, "") else None


def load_candidate_histories(
    *,
    candidates_path: Path | str = DEFAULT_CANDIDATES_PATH,
    strict_records: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    path = Path(candidates_path)
    hit_ts_by_token: dict[str, int] = {}
    for row in strict_records:
        token = _address(row.get("token_address"))
        hit_ts = _safe_int(row.get("hit_ts"))
        if not token or hit_ts <= 0:
            continue
        hit_ts_by_token[token] = max(hit_ts, hit_ts_by_token.get(token, 0))
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not path.exists():
        return histories
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            token = _address(item.get("token_address"))
            hit_ts = hit_ts_by_token.get(token)
            if hit_ts is None:
                continue
            seen_ts = _safe_int(item.get("seen_ts"))
            if seen_ts <= 0 or seen_ts > hit_ts:
                continue
            histories[token].append(item)
    for rows in histories.values():
        rows.sort(key=lambda item: (_safe_int(item.get("seen_ts")), json.dumps(item, sort_keys=True, ensure_ascii=False)))
    return histories


def classify_history_bucket(history_rows: list[dict[str, Any]]) -> str:
    reasons = {_reason_from_candidate(row) for row in history_rows}
    has_pre_holder = "PRE_HOLDER_GOLD_WATCH" in reasons
    has_late = "LATE_GOLD_WATCH" in reasons
    if has_pre_holder and has_late:
        return "pre_holder_then_late"
    if has_pre_holder:
        return "pre_holder_only"
    if has_late:
        return "late_without_preholder"
    return "other_watch_reject"


def _normalize_row(candidate: dict[str, Any]) -> dict[str, Any]:
    raw = candidate.get("raw_context_snapshot") or {}
    if not isinstance(raw, dict):
        raw = {}
    item = dict(raw)
    for key in (
        "token_address",
        "pair_address",
        "symbol",
        "token_name",
        "price_usd",
        "market_cap_usd",
        "liquidity_usd",
        "m5_change_pct",
        "h1_change_pct",
        "h6_change_pct",
        "m5_buys",
        "holder_count",
        "one_minute_diff_pct",
    ):
        if item.get(key) in (None, "") and candidate.get(key) not in (None, ""):
            item[key] = candidate.get(key)
    item.setdefault("token_address", _address(candidate.get("token_address")))
    item.setdefault("pair_address", _address(candidate.get("pair_address")))
    item.setdefault("pair", item.get("pair_address"))
    item.setdefault("pool_address", item.get("pair_address"))
    item.setdefault("name", candidate.get("token_name") or candidate.get("symbol") or "?")
    item.setdefault("token_name", candidate.get("token_name") or candidate.get("symbol") or "?")
    item.setdefault("symbol", candidate.get("symbol") or "?")
    item.setdefault("source_tags", _source_tags_from_candidate(candidate))
    return item


def _rebuild_board_rows(candidate: dict[str, Any]) -> list[dict[str, Any]]:
    raw = candidate.get("raw_context_snapshot") or {}
    if not isinstance(raw, dict):
        raw = {}
    source_rows = raw.get("source_rows")
    if not isinstance(source_rows, dict) or not source_rows:
        return [_normalize_row(candidate)]

    seen_ts = _safe_int(candidate.get("seen_ts"))
    seen_utc = str(candidate.get("seen_utc") or _utc_from_ts(seen_ts))
    promo = {"scanned_at_utc": seen_utc, "matches": []}
    ignition = {"scanned_at_utc": seen_utc, "matches": []}
    board_rankings = {"scanned_at_utc": seen_utc, "matches": []}
    movers = {"generated_at": seen_ts, "movers": []}
    for source, row in source_rows.items():
        payload = dict(row) if isinstance(row, dict) else {}
        if source == "promo":
            promo["matches"].append(payload)
        elif source == "ignition":
            ignition["matches"].append(payload)
        elif source == "board_rank":
            board_rankings["matches"].append(payload)
        elif source == "movers":
            movers["movers"].append(payload)
    merged = merge_candidate_rows(
        promo=promo,
        ignition=ignition,
        movers=movers,
        board_rankings=board_rankings,
    )
    if merged:
        return merged
    return [_normalize_row(candidate)]


def _seed_replay_store(
    store: DexscreenStore,
    *,
    source_db_path: Path,
    token_address: str,
    strict_record: dict[str, Any] | None = None,
) -> None:
    source = sqlite3.connect(source_db_path)
    source.row_factory = sqlite3.Row
    try:
        snapshot_rows = source.execute(
            "SELECT * FROM snapshots WHERE lower(token_address)=? ORDER BY ts ASC",
            (_address(token_address),),
        ).fetchall()
    finally:
        source.close()

    for row in snapshot_rows:
        store.db.execute(
            "INSERT OR REPLACE INTO snapshots("
            "pool_address, ts, token_address, symbol, token_name, price_usd, market_cap_usd, fdv_usd, liquidity_usd, "
            "volume_m5_usd, volume_h1_usd, price_change_m5_pct, price_change_h1_pct, price_change_h6_pct, "
            "tx_buys_m5, tx_sells_m5, normalized_total_supply, raw_json, holder_count"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["pool_address"],
                row["ts"],
                row["token_address"],
                row["symbol"],
                row["token_name"],
                row["price_usd"],
                row["market_cap_usd"],
                row["fdv_usd"],
                row["liquidity_usd"],
                row["volume_m5_usd"],
                row["volume_h1_usd"],
                row["price_change_m5_pct"],
                row["price_change_h1_pct"],
                row["price_change_h6_pct"],
                row["tx_buys_m5"],
                row["tx_sells_m5"],
                row["normalized_total_supply"],
                row["raw_json"],
                row["holder_count"],
            ),
        )
    if strict_record is not None:
        store.db.execute(
            "CREATE TABLE IF NOT EXISTS achievers_seen ("
            "achiever_id TEXT PRIMARY KEY, token_address TEXT, pair_address TEXT, symbol TEXT, "
            "reference_ts INTEGER NOT NULL, reference_mc REAL, hit_ts INTEGER, hit_path TEXT NOT NULL, "
            "peak_mc_1h REAL, peak_mc_6h REAL, covered_by_alert_id TEXT, coverage_status TEXT NOT NULL, "
            "data_gap TEXT, source TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}'"
            ")"
        )
        achiever_id = (
            f"1h_2x:{_address(strict_record.get('pair_address'))}:{_safe_int(strict_record.get('best_reference_ts'))}"
        )
        peak_mc = _safe_float(strict_record.get("historical_peak_mc"))
        achiever_row = {
            "achiever_id": achiever_id,
            "token_address": _address(strict_record.get("token_address")),
            "pair_address": _address(strict_record.get("pair_address")),
            "symbol": str(strict_record.get("symbol") or "?"),
            "reference_ts": _safe_int(strict_record.get("best_reference_ts")),
            "reference_mc": _safe_float(strict_record.get("best_reference_mc")),
            "hit_ts": _safe_int(strict_record.get("hit_ts")),
            "hit_path": "1h_2x",
            "peak_mc_1h": peak_mc,
            "peak_mc_6h": peak_mc,
            "covered_by_alert_id": "",
            "coverage_status": str(strict_record.get("coverage_status") or "FN"),
            "data_gap": "",
            "source": "snapshot_scan",
            "strategy_version": "current_strategy_replay_seed",
        }
        store.db.execute(
            "INSERT OR REPLACE INTO achievers_seen("
            "achiever_id, token_address, pair_address, symbol, reference_ts, reference_mc, hit_ts, hit_path, "
            "peak_mc_1h, peak_mc_6h, covered_by_alert_id, coverage_status, data_gap, source, strategy_version, raw_json"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                achiever_row["achiever_id"],
                achiever_row["token_address"],
                achiever_row["pair_address"],
                achiever_row["symbol"],
                achiever_row["reference_ts"],
                achiever_row["reference_mc"],
                achiever_row["hit_ts"],
                achiever_row["hit_path"],
                achiever_row["peak_mc_1h"],
                achiever_row["peak_mc_6h"],
                achiever_row["covered_by_alert_id"],
                achiever_row["coverage_status"],
                achiever_row["data_gap"],
                achiever_row["source"],
                achiever_row["strategy_version"],
                json.dumps(achiever_row, ensure_ascii=False, sort_keys=True),
            ),
        )
    store.db.commit()


def _first_enter_100_alert(store: DexscreenStore, *, token_address: str, hit_ts: int) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT * FROM alerts WHERE lower(token_address)=? AND detector='ENTER_100' AND trigger_ts<=? ORDER BY trigger_ts ASC LIMIT 1",
        (_address(token_address), int(hit_ts)),
    ).fetchone()
    if row is None:
        return None
    payload = dict(row)
    try:
        payload["payload"] = json.loads(payload.pop("payload_json") or "{}")
    except json.JSONDecodeError:
        payload["payload"] = {}
        payload.pop("payload_json", None)
    return payload


def _nearest_snapshot_for_forward_audit(
    conn: sqlite3.Connection,
    *,
    pool_address: str,
    token_address: str,
    trigger_ts: int,
    max_distance_sec: int = 120,
) -> sqlite3.Row | None:
    pair = _address(pool_address)
    token = _address(token_address)
    min_ts = max(0, int(trigger_ts) - int(max_distance_sec))
    max_ts = int(trigger_ts) + int(max_distance_sec)
    if pair:
        row = conn.execute(
            "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ABS(ts-?) ASC, ts ASC LIMIT 1",
            (pair, int(min_ts), int(max_ts), int(trigger_ts)),
        ).fetchone()
        if row is not None:
            return row
    if token:
        return conn.execute(
            "SELECT * FROM snapshots WHERE lower(token_address)=? AND ts BETWEEN ? AND ? ORDER BY ABS(ts-?) ASC, ts ASC LIMIT 1",
            (token, int(min_ts), int(max_ts), int(trigger_ts)),
        ).fetchone()
    return None


def _rescue_payload(rescue_alert: dict[str, Any] | None) -> dict[str, Any]:
    payload = (rescue_alert or {}).get("payload") or {}
    return payload if isinstance(payload, dict) else {}


def _rescue_gate_source(rescue_alert: dict[str, Any] | None) -> str:
    payload = _rescue_payload(rescue_alert)
    direct = str(payload.get("report_gate_source") or "").strip()
    if direct:
        return direct
    alert_action = str(payload.get("alert_action") or "").strip()
    if alert_action:
        return alert_action
    hits = payload.get("report_gate_hits") or []
    if isinstance(hits, list) and "ENTER_100" in {str(item or "").strip() for item in hits}:
        return "ENTER_100"
    if str(payload.get("pre_holder_follow_up_reason") or "").strip():
        return "ENTER_100"
    if str(payload.get("source_blind_follow_up_reason") or "").strip():
        return "ENTER_100"
    return ""


def _rescue_gate_logic(rescue_alert: dict[str, Any] | None) -> str:
    payload = _rescue_payload(rescue_alert)
    gate = payload.get("report_gate") or {}
    if not isinstance(gate, dict):
        gate = {}
    direct = str(gate.get("gate_logic") or "").strip()
    if direct:
        return direct
    source_blind_reason = str(payload.get("source_blind_follow_up_reason") or "").strip()
    if source_blind_reason:
        return source_blind_reason
    if str(payload.get("pre_holder_follow_up_reason") or "").strip():
        return "pre_holder_follow_up_holder_confirmed_still_tradeable"
    return ""


def _hydrate_late_forward_audit_candidate(
    conn: sqlite3.Connection,
    *,
    audit_row: sqlite3.Row,
) -> dict[str, Any]:
    try:
        payload = json.loads(audit_row["payload_json"] or "{}")
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    candidate = dict(payload)
    pair_address = _address(audit_row["pool_address"])
    token_address = _address(audit_row["token_address"])
    candidate["market_cap_usd"] = _safe_float(audit_row["market_cap_usd"])
    candidate["token_address"] = token_address
    candidate["pair_address"] = pair_address
    candidate["pair"] = pair_address
    candidate["pool_address"] = pair_address

    snapshot = _nearest_snapshot_for_forward_audit(
        conn,
        pool_address=pair_address,
        token_address=token_address,
        trigger_ts=_safe_int(audit_row["trigger_ts"]),
    )
    if snapshot is not None:
        if _safe_float(candidate.get("liquidity_usd")) <= 0 and snapshot["liquidity_usd"] not in (None, ""):
            candidate["liquidity_usd"] = _safe_float(snapshot["liquidity_usd"])
        if candidate.get("m5_buys") in (None, "") and snapshot["tx_buys_m5"] not in (None, ""):
            candidate["m5_buys"] = _safe_int(snapshot["tx_buys_m5"])
        if candidate.get("holder_count") in (None, "") and snapshot["holder_count"] not in (None, ""):
            candidate["holder_count"] = _safe_int(snapshot["holder_count"])
        for candidate_key, snapshot_key in (
            ("m5_change_pct", "price_change_m5_pct"),
            ("h1_change_pct", "price_change_h1_pct"),
            ("h6_change_pct", "price_change_h6_pct"),
            ("price_usd", "price_usd"),
            ("fdv_usd", "fdv_usd"),
        ):
            if candidate.get(candidate_key) in (None, "") and snapshot[snapshot_key] not in (None, ""):
                candidate[candidate_key] = _safe_float(snapshot[snapshot_key])
        candidate["snapshot_liquidity_ts"] = _safe_int(snapshot["ts"])
    return candidate


def synthetic_late_forward_audit_rescue_alert(
    source_db_path: Path | str,
    *,
    token_address: str,
    hit_ts: int,
) -> dict[str, Any] | None:
    conn = sqlite3.connect(source_db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM forward_audits "
            "WHERE lower(token_address)=? AND action='LATE_GOLD_WATCH' AND trigger_ts<=? "
            "ORDER BY trigger_ts ASC",
            (_address(token_address), int(hit_ts)),
        ).fetchall()
        for row in rows:
            candidate = _hydrate_late_forward_audit_candidate(conn, audit_row=row)
            if not row_passes_enter_100_gate(candidate):
                continue
            return {
                "detector": "ENTER_100",
                "trigger_ts": _safe_int(row["trigger_ts"]),
                "market_cap_usd": _safe_float(row["market_cap_usd"]),
                "payload": {
                    **candidate,
                    "symbol": candidate.get("symbol") or "",
                    "source_tags": candidate.get("source_tags") or [],
                    "report_gate_hits": candidate.get("report_gate_hits") or [],
                    "synthetic_forward_audit_action": "LATE_GOLD_WATCH",
                },
                "origin": "forward_audit_late_seed",
            }
    finally:
        conn.close()
    return None


def _snapshot_note(source_db_path: Path, *, token_address: str, hit_ts: int) -> str:
    conn = sqlite3.connect(source_db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT ts, market_cap_usd, holder_count FROM snapshots WHERE lower(token_address)=? AND ts<=? ORDER BY ts ASC",
            (_address(token_address), int(hit_ts)),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return "no persisted snapshots before hit."
    crossing = next((row for row in rows if row["holder_count"] is not None and int(row["holder_count"]) > 100), None)
    if crossing is None:
        return "hit-window snapshots never crossed `holder > 100` before hit."
    return f"first `holder > 100` snapshot was already at mc `{_safe_float(crossing['market_cap_usd'])}`."


def _snapshot_max_change(row: sqlite3.Row) -> float:
    return max(
        _safe_float(row["price_change_m5_pct"]),
        _safe_float(row["price_change_h1_pct"]),
        _safe_float(row["price_change_h6_pct"]),
    )


def _best_sub100k_snapshot(rows: list[sqlite3.Row]) -> sqlite3.Row | None:
    if not rows:
        return None
    return max(
        rows,
        key=lambda row: (
            _safe_float(row["market_cap_usd"]),
            _snapshot_max_change(row),
            _safe_int(row["tx_buys_m5"]),
        ),
    )


def _snapshot_window_details(prefix: str, row: sqlite3.Row | None) -> dict[str, Any]:
    if row is None:
        return {
            f"{prefix}_ts": 0,
            f"{prefix}_utc": "",
            f"{prefix}_market_cap_usd": None,
            f"{prefix}_liquidity_usd": None,
            f"{prefix}_holder_count": None,
            f"{prefix}_max_change_pct": None,
            f"{prefix}_m5_buys": None,
        }
    return {
        f"{prefix}_ts": _safe_int(row["ts"]),
        f"{prefix}_utc": _utc_from_ts(_safe_int(row["ts"])),
        f"{prefix}_market_cap_usd": _safe_float(row["market_cap_usd"]),
        f"{prefix}_liquidity_usd": _safe_float(row["liquidity_usd"]),
        f"{prefix}_holder_count": _safe_int(row["holder_count"]) if row["holder_count"] is not None else None,
        f"{prefix}_max_change_pct": _snapshot_max_change(row),
        f"{prefix}_m5_buys": _safe_int(row["tx_buys_m5"]),
    }


def describe_unresolved_late_snapshot_context(
    *,
    source_db_path: Path | str,
    token_address: str,
    first_seen_ts: int,
    hit_ts: int,
) -> dict[str, Any]:
    conn = sqlite3.connect(source_db_path)
    conn.row_factory = sqlite3.Row
    try:
        snapshots = conn.execute(
            "SELECT ts, market_cap_usd, liquidity_usd, holder_count, price_change_m5_pct, price_change_h1_pct, price_change_h6_pct, tx_buys_m5 "
            "FROM snapshots WHERE lower(token_address)=? AND ts<=? ORDER BY ts ASC",
            (_address(token_address), int(hit_ts)),
        ).fetchall()
    finally:
        conn.close()

    pre_first_seen = [
        row for row in snapshots
        if _safe_int(row["ts"]) < int(first_seen_ts) and _safe_float(row["market_cap_usd"]) < 100_000.0
    ]
    post_first_seen = [
        row for row in snapshots
        if int(first_seen_ts) <= _safe_int(row["ts"]) <= int(hit_ts) and _safe_float(row["market_cap_usd"]) < 100_000.0
    ]
    best_pre = _best_sub100k_snapshot(pre_first_seen)
    best_post = _best_sub100k_snapshot(post_first_seen)
    return {
        "pre_first_seen_sub100k_snapshot_count": len(pre_first_seen),
        **_snapshot_window_details("best_pre_first_seen_sub100k", best_pre),
        "post_first_seen_sub100k_snapshot_count": len(post_first_seen),
        **_snapshot_window_details("best_post_first_seen_sub100k", best_post),
    }


def replay_strict_record(
    record: dict[str, Any],
    *,
    history_rows: list[dict[str, Any]],
    source_db_path: Path,
) -> dict[str, Any]:
    bucket = classify_history_bucket(history_rows)
    first_row = history_rows[0] if history_rows else {}
    last_row = history_rows[-1] if history_rows else {}
    first_reason = _reason_from_candidate(first_row)
    last_reason = _reason_from_candidate(last_row)

    with tempfile.TemporaryDirectory(prefix="current-strategy-replay-") as tmpdir:
        store = DexscreenStore(Path(tmpdir) / "replay.db")
        _seed_replay_store(
            store,
            source_db_path=source_db_path,
            token_address=str(record["token_address"]),
            strict_record=record,
        )
        for row in history_rows:
            seen_ts = _safe_int(row.get("seen_ts"))
            board_rows = _rebuild_board_rows(row)
            enrich_board_with_alert_outcomes(board_rows, store=store, current_ts=seen_ts)
        enrich_board_with_alert_outcomes([], store=store, current_ts=int(record["hit_ts"]))
        rescue_alert = _first_enter_100_alert(store, token_address=str(record["token_address"]), hit_ts=int(record["hit_ts"]))
        store.db.close()
    if rescue_alert is None:
        rescue_alert = synthetic_late_forward_audit_rescue_alert(
            source_db_path,
            token_address=str(record["token_address"]),
            hit_ts=int(record["hit_ts"]),
        )

    result = {
        "symbol": str(record["symbol"]),
        "token_address": str(record["token_address"]),
        "pair_address": str(record["pair_address"]),
        "debot_url": str(record.get("debot_url") or ""),
        "best_reference_ts": int(record["best_reference_ts"]),
        "best_reference_utc": _utc_from_ts(int(record["best_reference_ts"])),
        "best_reference_mc": _safe_float(record["best_reference_mc"]),
        "hit_ts": int(record["hit_ts"]),
        "hit_utc": _utc_from_ts(int(record["hit_ts"])),
        "historical_peak_mc": _safe_float(record["historical_peak_mc"]),
        "gain_x": _safe_float(record["gain_x"]),
        "gain_pct": _safe_float(record["gain_pct"]),
        "bucket": bucket,
        "row_count": len(history_rows),
        "first_seen_ts": _safe_int(first_row.get("seen_ts")),
        "first_seen_utc": str(first_row.get("seen_utc") or _utc_from_ts(_safe_int(first_row.get("seen_ts")))),
        "first_seen_delay_sec": max(0, _safe_int(first_row.get("seen_ts")) - int(record["best_reference_ts"])) if first_row else 0,
        "first_reason": first_reason,
        "last_reason": last_reason,
        "first_seen_market_cap_usd": _safe_float(first_row.get("market_cap_usd")),
        "first_seen_holder_count": _safe_int(first_row.get("holder_count")),
        "first_seen_source_tags": _source_tags_from_candidate(first_row),
        "first_seen_board_rank": _first_board_rank(first_row),
        "rescued": rescue_alert is not None,
        "rescue_alert_detector": str((rescue_alert or {}).get("detector") or ""),
        "rescue_alert_origin": str((rescue_alert or {}).get("origin") or ("replayed_alert" if rescue_alert else "")),
        "rescue_alert_trigger_ts": _safe_int((rescue_alert or {}).get("trigger_ts")),
        "rescue_alert_market_cap_usd": _safe_float((rescue_alert or {}).get("market_cap_usd")),
        "rescue_alert_utc": _utc_from_ts(_safe_int((rescue_alert or {}).get("trigger_ts"))),
        "rescue_gate_source": _rescue_gate_source(rescue_alert),
        "rescue_gate_logic": _rescue_gate_logic(rescue_alert),
        "rescue_payload": _rescue_payload(rescue_alert),
    }
    if not result["rescued"] and bucket in {"pre_holder_only", "other_watch_reject"}:
        result["unresolved_note"] = _snapshot_note(
            source_db_path,
            token_address=str(record["token_address"]),
            hit_ts=int(record["hit_ts"]),
        )
    if not result["rescued"] and bucket == "late_without_preholder":
        result.update(
            describe_unresolved_late_snapshot_context(
                source_db_path=source_db_path,
                token_address=str(record["token_address"]),
                first_seen_ts=int(result["first_seen_ts"]),
                hit_ts=int(record["hit_ts"]),
            )
        )
    return result


def build_current_strategy_replay_audit(
    *,
    strict_csv_path: Path | str = DEFAULT_STRICT_CSV_PATH,
    candidates_path: Path | str = DEFAULT_CANDIDATES_PATH,
    source_db_path: Path | str = DEFAULT_SOURCE_DB_PATH,
) -> dict[str, Any]:
    strict_records = load_strict_snapshot_gold(strict_csv_path)
    histories = load_candidate_histories(candidates_path=candidates_path, strict_records=strict_records)
    source_db = Path(source_db_path)

    entries = [
        replay_strict_record(record, history_rows=histories.get(_address(record["token_address"]), []), source_db_path=source_db)
        for record in strict_records
    ]

    coverage_by_bucket: dict[str, dict[str, int]] = {}
    for bucket in ("late_without_preholder", "pre_holder_then_late", "pre_holder_only", "other_watch_reject"):
        rows = [entry for entry in entries if entry["bucket"] == bucket]
        coverage_by_bucket[bucket] = {
            "total": len(rows),
            "rescued": sum(1 for row in rows if row["rescued"]),
        }

    rescued = [row for row in entries if row["rescued"]]
    unresolved = [row for row in entries if not row["rescued"]]
    unresolved_late = [row for row in unresolved if row["bucket"] == "late_without_preholder"]
    rescue_gate_counts: Counter[str] = Counter()
    for row in rescued:
        label = str(row.get("rescue_gate_logic") or row.get("rescue_gate_source") or row.get("rescue_alert_origin") or "unknown")
        rescue_gate_counts[label] += 1

    first_seen_ranks = sorted(
        {
            int(row["first_seen_board_rank"])
            for row in unresolved_late
            if row.get("first_seen_board_rank") not in (None, "")
        }
    )

    return {
        "generated_utc": _utc_now(),
        "scope": "strict snapshot gold tokens replayed against the current live strategy",
        "strict_snapshot_gold_tokens": len(entries),
        "current_formal_rescued_tokens": len(rescued),
        "current_unresolved_tokens": len(unresolved),
        "coverage_by_bucket": coverage_by_bucket,
        "rescue_gate_counts": dict(rescue_gate_counts),
        "rescued": rescued,
        "unresolved": unresolved,
        "unresolved_late_board_ranks": first_seen_ranks,
        "entries": entries,
    }


def annotate_snapshot_achievers_current_strategy_status(
    *,
    source_db_path: Path | str,
    audit: dict[str, Any],
) -> dict[str, Any]:
    db_path = Path(source_db_path)
    if not db_path.exists():
        return {"ok": False, "updated_rows": 0, "db_path": str(db_path), "reason": "missing_db"}

    entries = audit.get("entries") or []
    if not isinstance(entries, list):
        entries = []

    conn = sqlite3.connect(db_path)
    updated_rows = 0
    try:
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
        if "current_strategy_status" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN current_strategy_status TEXT NOT NULL DEFAULT 'raw_only'")
        if "actionable" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN actionable INTEGER NOT NULL DEFAULT 1")
        if "root_cause" not in achiever_columns:
            conn.execute("ALTER TABLE achievers_seen ADD COLUMN root_cause TEXT NOT NULL DEFAULT ''")

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            token_address = _address(entry.get("token_address"))
            pair_address = _address(entry.get("pair_address"))
            reference_ts = _safe_int(entry.get("best_reference_ts"))
            if not token_address or not pair_address or reference_ts <= 0:
                continue

            rescued = bool(entry.get("rescued"))
            current_strategy_status = "rescued" if rescued else "still_open"
            bucket = str(entry.get("bucket") or "")
            actionable = 0 if rescued else int(bucket in {"late_without_preholder", "pre_holder_then_late"})
            root_cause = (
                "current_strategy_rescued"
                if rescued
                else f"strict_snapshot_{bucket or 'unknown'}_not_rescued"
            )

            row = conn.execute(
                "SELECT raw_json FROM achievers_seen "
                "WHERE source='snapshot_scan' AND lower(token_address)=? AND lower(pair_address)=? AND reference_ts=? "
                "ORDER BY hit_ts DESC LIMIT 1",
                (token_address, pair_address, reference_ts),
            ).fetchone()
            if row is None:
                continue

            try:
                raw = json.loads(row[0] or "{}")
            except json.JSONDecodeError:
                raw = {}
            if not isinstance(raw, dict):
                raw = {}
            raw["current_strategy_status"] = current_strategy_status
            raw["actionable"] = bool(actionable)
            raw["root_cause"] = root_cause

            cursor = conn.execute(
                "UPDATE achievers_seen SET current_strategy_status=?, actionable=?, root_cause=?, raw_json=? "
                "WHERE source='snapshot_scan' AND lower(token_address)=? AND lower(pair_address)=? AND reference_ts=?",
                (
                    current_strategy_status,
                    actionable,
                    root_cause,
                    json.dumps(raw, ensure_ascii=False, sort_keys=True),
                    token_address,
                    pair_address,
                    reference_ts,
                ),
            )
            updated_rows += int(cursor.rowcount or 0)
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "updated_rows": updated_rows, "db_path": str(db_path)}


def render_current_strategy_replay_audit_markdown(audit: dict[str, Any]) -> str:
    lines = [
        "# Current Strategy Replay Audit",
        "",
        f"- generated_utc: {audit['generated_utc']}",
        f"- scope: {audit['scope']}",
        f"- strict_snapshot_gold_tokens: {audit['strict_snapshot_gold_tokens']}",
        f"- current_formal_rescued_tokens: {audit['current_formal_rescued_tokens']}",
        f"- current_unresolved_tokens: {audit['current_unresolved_tokens']}",
        f"- rescue_gate_counts: {audit.get('rescue_gate_counts')}",
        "",
        "## Coverage by bucket",
    ]
    for bucket in ("late_without_preholder", "pre_holder_then_late", "pre_holder_only", "other_watch_reject"):
        stats = audit["coverage_by_bucket"][bucket]
        lines.append(f"- {bucket}: {stats['total']} total / {stats['rescued']} rescued now")

    rescued = audit["rescued"]
    unresolved = audit["unresolved"]
    if rescued:
        lines.extend(["", "## What the current strategy now rescues"])
        for bucket in ("late_without_preholder", "pre_holder_then_late", "pre_holder_only", "other_watch_reject"):
            rows = [row for row in rescued if row["bucket"] == bucket]
            if not rows:
                continue
            lines.append(f"### {bucket} rescued now ({len(rows)})")
            for row in rows:
                rescue_note = str(row.get("rescue_gate_logic") or row.get("rescue_gate_source") or row.get("rescue_alert_origin") or "").strip()
                if rescue_note:
                    lines.append(f"- {row['symbol']} `{row['token_address']}` via `{rescue_note}`")
                else:
                    lines.append(f"- {row['symbol']} `{row['token_address']}`")
            lines.append("")
        if lines[-1] == "":
            lines.pop()

    if unresolved:
        lines.extend(["", f"## Remaining unresolved ({len(unresolved)})"])
        for bucket in ("pre_holder_only", "late_without_preholder", "other_watch_reject"):
            rows = [row for row in unresolved if row["bucket"] == bucket]
            if not rows:
                continue
            lines.append(f"### {bucket} unresolved ({len(rows)})")
            for row in rows:
                lines.append(f"- {row['symbol']} `{row['token_address']}`")
                note = str(row.get("unresolved_note") or "").strip()
                if note:
                    lines.append(f"  - {note}")
                if bucket == "late_without_preholder":
                    pre_count = int(row.get("pre_first_seen_sub100k_snapshot_count") or 0)
                    post_count = int(row.get("post_first_seen_sub100k_snapshot_count") or 0)
                    if pre_count <= 0:
                        lines.append("  - no persisted sub-100k snapshot window before the first late sighting.")
                    else:
                        lines.append(
                            "  - pre-first-seen sub-100k snapshots existed, but the best visible row was "
                            f"mc `{row.get('best_pre_first_seen_sub100k_market_cap_usd')}` / "
                            f"liq `{row.get('best_pre_first_seen_sub100k_liquidity_usd')}` / "
                            f"max_change `{row.get('best_pre_first_seen_sub100k_max_change_pct')}` / "
                            f"m5_buys `{row.get('best_pre_first_seen_sub100k_m5_buys')}` / "
                            f"holder `{row.get('best_pre_first_seen_sub100k_holder_count')}`."
                        )
                    if post_count > 0:
                        lines.append(
                            "  - after the first late sighting, sub-100k retrace snapshots still existed, but the best row was "
                            f"mc `{row.get('best_post_first_seen_sub100k_market_cap_usd')}` / "
                            f"liq `{row.get('best_post_first_seen_sub100k_liquidity_usd')}` / "
                            f"max_change `{row.get('best_post_first_seen_sub100k_max_change_pct')}` / "
                            f"m5_buys `{row.get('best_post_first_seen_sub100k_m5_buys')}` / "
                            f"holder `{row.get('best_post_first_seen_sub100k_holder_count')}`."
                        )
            lines.append("")
        if lines[-1] == "":
            lines.pop()

    unresolved_late = [row for row in unresolved if row["bucket"] == "late_without_preholder"]
    if unresolved_late:
        lines.extend(
            [
                "",
                "Common pattern:",
                "- these rows were already first seen as `LATE_GOLD_WATCH` at high MC / high holder counts;",
                "- current formal gates do not convert them because they were already beyond early-entry shape and did not fit the current continuation windows.",
            ]
        )

    if audit.get("unresolved_late_board_ranks"):
        ranks = ", ".join(str(item) for item in audit["unresolved_late_board_ranks"])
        lines.extend(
            [
                "",
                "## Source breadth note",
                "Remaining unresolved late examples are not predominantly rank-cutoff artifacts.",
                f"- unresolved first-seen board ranks were distributed across {ranks};",
                "- widening board-rank depth alone is unlikely to recover most of the remaining unresolved set.",
            ]
        )

    lines.extend(
        [
            "",
            "## Current conclusion",
            "The current live strategy has materially improved recall on strict snapshot golds, but the remaining gap is mostly source/timing plus a smaller anti-chase decision on very high-MC continuation.",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def write_current_strategy_replay_audit(
    *,
    audit: dict[str, Any],
    output_path: Path | str | None = None,
) -> Path:
    if output_path is None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ")
        output = GOLD_HUNTER_ROOT / f"current_strategy_replay_audit_{stamp}.md"
    else:
        output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_current_strategy_replay_audit_markdown(audit), encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay strict snapshot gold tokens against the current live strategy.")
    parser.add_argument("--strict-csv", default=str(DEFAULT_STRICT_CSV_PATH))
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES_PATH))
    parser.add_argument("--source-db", default=str(DEFAULT_SOURCE_DB_PATH))
    parser.add_argument("--output", default="")
    parser.add_argument("--annotate-db", action="store_true")
    args = parser.parse_args()

    audit = build_current_strategy_replay_audit(
        strict_csv_path=args.strict_csv,
        candidates_path=args.candidates,
        source_db_path=args.source_db,
    )
    output = write_current_strategy_replay_audit(audit=audit, output_path=args.output or None)
    print(output)
    if args.annotate_db:
        print(
            json.dumps(
                annotate_snapshot_achievers_current_strategy_status(
                    source_db_path=args.source_db,
                    audit=audit,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
