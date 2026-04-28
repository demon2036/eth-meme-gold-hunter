from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


FIRST_CYCLE_SECONDS = 60
ONE_HOUR_SECONDS = 3600
SIX_HOUR_SECONDS = 21600
GOLD_MARKET_CAP_USD = 100_000.0
ONE_HOUR_DOUBLE_GAIN_PCT = 100.0
SIX_HOUR_FIVE_X_GAIN_PCT = 400.0


class EthBoardStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path)
        self.db.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS board_scan_runs ("
            "scan_run_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "scanned_at_ts INTEGER NOT NULL, "
            "warning_text TEXT NOT NULL DEFAULT ''"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS board_scan_rows ("
            "scan_row_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "scan_run_id INTEGER NOT NULL, "
            "timeframe TEXT NOT NULL, "
            "board_rank INTEGER NOT NULL, "
            "pair_address TEXT NOT NULL, "
            "token_address TEXT NOT NULL, "
            "symbol TEXT NOT NULL, "
            "token_name TEXT NOT NULL, "
            "price_change_pct REAL NOT NULL, "
            "market_cap_usd REAL, "
            "fdv_usd REAL, "
            "liquidity_usd REAL, "
            "price_usd REAL, "
            "raw_json TEXT NOT NULL DEFAULT '{}'"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS tracked_sessions ("
            "session_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "token_address TEXT NOT NULL, "
            "first_seen_at INTEGER NOT NULL, "
            "latest_seen_at INTEGER NOT NULL, "
            "first_seen_market_cap_usd REAL, "
            "session_baseline_ts INTEGER, "
            "session_baseline_market_cap_usd REAL, "
            "latest_emitted_alert_at INTEGER, "
            "finalized_at INTEGER, "
            "first_pair_address TEXT NOT NULL, "
            "latest_pair_address TEXT NOT NULL, "
            "symbol TEXT NOT NULL, "
            "token_name TEXT NOT NULL, "
            "latest_timeframe TEXT NOT NULL, "
            "latest_price_change_pct REAL NOT NULL DEFAULT 0, "
            "latest_liquidity_usd REAL, "
            "latest_price_usd REAL, "
            "latest_fdv_usd REAL, "
            "board_context_json TEXT NOT NULL DEFAULT '{}'"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS tracked_snapshots ("
            "snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "session_id INTEGER NOT NULL, "
            "token_address TEXT NOT NULL, "
            "pair_address TEXT NOT NULL, "
            "tracked_at_ts INTEGER NOT NULL, "
            "source_kind TEXT NOT NULL, "
            "market_cap_usd REAL, "
            "fdv_usd REAL, "
            "liquidity_usd REAL, "
            "price_usd REAL, "
            "volume_m5_usd REAL, "
            "volume_h1_usd REAL, "
            "price_change_m5_pct REAL, "
            "price_change_h1_pct REAL, "
            "raw_json TEXT NOT NULL DEFAULT '{}', "
            "UNIQUE(session_id, tracked_at_ts, pair_address)"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS strategy_alerts ("
            "alert_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "session_id INTEGER NOT NULL, "
            "strategy_name TEXT NOT NULL, "
            "token_address TEXT NOT NULL, "
            "pair_address TEXT NOT NULL, "
            "alert_emitted_at INTEGER NOT NULL, "
            "alert_market_cap_usd REAL NOT NULL, "
            "alert_price_usd REAL, "
            "decision_context_json TEXT NOT NULL DEFAULT '{}'"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS alert_evaluations ("
            "alert_id INTEGER PRIMARY KEY, "
            "session_id INTEGER NOT NULL, "
            "alert_emitted_at INTEGER NOT NULL, "
            "first_market_cap_100k_usd_1h REAL, "
            "first_market_cap_100k_ts_1h INTEGER, "
            "peak_market_cap_usd_1h REAL, "
            "peak_market_cap_ts_1h INTEGER, "
            "gain_pct_1h REAL, "
            "peak_market_cap_usd_6h REAL, "
            "peak_market_cap_ts_6h INTEGER, "
            "gain_pct_6h REAL, "
            "outcome_status TEXT NOT NULL, "
            "is_hit INTEGER NOT NULL DEFAULT 0, "
            "evaluated_at_ts INTEGER NOT NULL"
            ")"
        )
        self._ensure_column("alert_evaluations", "first_market_cap_100k_usd_1h", "REAL")
        self._ensure_column("alert_evaluations", "first_market_cap_100k_ts_1h", "INTEGER")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS session_gold_outcomes ("
            "session_id INTEGER PRIMARY KEY, "
            "token_address TEXT NOT NULL, "
            "first_seen_at INTEGER NOT NULL, "
            "session_baseline_ts INTEGER, "
            "session_baseline_market_cap_usd REAL, "
            "peak_market_cap_usd_1h REAL, "
            "peak_market_cap_ts_1h INTEGER, "
            "gain_pct_1h REAL, "
            "peak_market_cap_usd_6h REAL, "
            "peak_market_cap_ts_6h INTEGER, "
            "gain_pct_6h REAL, "
            "qualification_path TEXT NOT NULL DEFAULT '', "
            "decisive_qualification_ts INTEGER, "
            "qualifies_gold_dog INTEGER NOT NULL DEFAULT 0, "
            "outcome_status TEXT NOT NULL, "
            "evaluated_at_ts INTEGER NOT NULL"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS severe_misses ("
            "session_id INTEGER PRIMARY KEY, "
            "token_address TEXT NOT NULL, "
            "first_seen_at INTEGER NOT NULL, "
            "decisive_qualification_ts INTEGER, "
            "qualification_path TEXT NOT NULL DEFAULT '', "
            "is_severe_miss INTEGER NOT NULL DEFAULT 0, "
            "miss_reason TEXT NOT NULL DEFAULT '', "
            "evaluated_at_ts INTEGER NOT NULL"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS runtime_state ("
            "key TEXT PRIMARY KEY, "
            "value TEXT NOT NULL"
            ")"
        )
        self.db.commit()

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        rows = self.db.execute(f"PRAGMA table_info({table})").fetchall()
        if any(str(row["name"]) == column for row in rows):
            return
        self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def create_scan_run(self, *, scanned_at_ts: int, warnings: list[str] | None = None) -> int:
        cursor = self.db.execute(
            "INSERT INTO board_scan_runs(scanned_at_ts, warning_text) VALUES (?, ?)",
            (int(scanned_at_ts), " | ".join(warnings or [])),
        )
        self.db.commit()
        return int(cursor.lastrowid)

    def insert_board_rows(self, *, scan_run_id: int, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            self.db.execute(
                "INSERT INTO board_scan_rows("
                "scan_run_id, timeframe, board_rank, pair_address, token_address, symbol, token_name, "
                "price_change_pct, market_cap_usd, fdv_usd, liquidity_usd, price_usd, raw_json"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    int(scan_run_id),
                    str(row.get("timeframe") or ""),
                    int(row.get("board_rank") or 0),
                    str(row.get("pair_address") or "").lower(),
                    str(row.get("token_address") or "").lower(),
                    str(row.get("symbol") or ""),
                    str(row.get("token_name") or ""),
                    float(row.get("price_change_pct") or 0.0),
                    _optional_float(row.get("market_cap_usd")),
                    _optional_float(row.get("fdv_usd")),
                    _optional_float(row.get("liquidity_usd")),
                    _optional_float(row.get("price_usd")),
                    json.dumps(row.get("raw_json") or row.get("raw") or {}, ensure_ascii=False),
                ),
            )
        self.db.commit()

    def upsert_board_observation(
        self,
        *,
        token_address: str,
        pair_address: str,
        timeframe: str,
        observed_at_ts: int,
        board_rank: int,
        symbol: str,
        token_name: str,
        price_change_pct: float,
        market_cap_usd: float | None,
        fdv_usd: float | None,
        liquidity_usd: float | None,
        price_usd: float | None,
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        token_address = str(token_address).lower()
        pair_address = str(pair_address).lower()
        session = self._active_session_for_token(token_address)
        if session is None:
            baseline_ts = int(observed_at_ts) if market_cap_usd is not None else None
            baseline_mc = _optional_float(market_cap_usd)
            cursor = self.db.execute(
                "INSERT INTO tracked_sessions("
                "token_address, first_seen_at, latest_seen_at, first_seen_market_cap_usd, "
                "session_baseline_ts, session_baseline_market_cap_usd, latest_emitted_alert_at, finalized_at, "
                "first_pair_address, latest_pair_address, symbol, token_name, latest_timeframe, "
                "latest_price_change_pct, latest_liquidity_usd, latest_price_usd, latest_fdv_usd, board_context_json"
                ") VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    token_address,
                    int(observed_at_ts),
                    int(observed_at_ts),
                    _optional_float(market_cap_usd),
                    baseline_ts,
                    baseline_mc,
                    pair_address,
                    pair_address,
                    str(symbol),
                    str(token_name),
                    str(timeframe),
                    float(price_change_pct or 0.0),
                    _optional_float(liquidity_usd),
                    _optional_float(price_usd),
                    _optional_float(fdv_usd),
                    json.dumps(raw or {}, ensure_ascii=False),
                ),
            )
            self.db.commit()
            return self.get_session(int(cursor.lastrowid))

        self.db.execute(
            "UPDATE tracked_sessions SET latest_seen_at=?, latest_pair_address=?, latest_timeframe=?, "
            "latest_price_change_pct=?, latest_liquidity_usd=?, latest_price_usd=?, latest_fdv_usd=?, board_context_json=? "
            "WHERE session_id=?",
            (
                int(observed_at_ts),
                pair_address,
                str(timeframe),
                float(price_change_pct or 0.0),
                _optional_float(liquidity_usd),
                _optional_float(price_usd),
                _optional_float(fdv_usd),
                json.dumps(raw or {}, ensure_ascii=False),
                int(session["session_id"]),
            ),
        )
        if (
            session["session_baseline_market_cap_usd"] is None
            and market_cap_usd is not None
            and int(observed_at_ts) <= int(session["first_seen_at"]) + FIRST_CYCLE_SECONDS
        ):
            self.db.execute(
                "UPDATE tracked_sessions SET first_seen_market_cap_usd=COALESCE(first_seen_market_cap_usd, ?), "
                "session_baseline_ts=COALESCE(session_baseline_ts, ?), "
                "session_baseline_market_cap_usd=COALESCE(session_baseline_market_cap_usd, ?) "
                "WHERE session_id=?",
                (_optional_float(market_cap_usd), int(observed_at_ts), _optional_float(market_cap_usd), int(session["session_id"])),
            )
        self.db.commit()
        return self.get_session(int(session["session_id"]))

    def insert_tracked_snapshot(
        self,
        *,
        session_id: int,
        token_address: str,
        pair_address: str,
        tracked_at_ts: int,
        source_kind: str,
        market_cap_usd: float | None,
        fdv_usd: float | None,
        liquidity_usd: float | None,
        price_usd: float | None,
        volume_m5_usd: float | None,
        volume_h1_usd: float | None,
        price_change_m5_pct: float | None,
        price_change_h1_pct: float | None,
        raw: dict[str, Any],
    ) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO tracked_snapshots("
            "session_id, token_address, pair_address, tracked_at_ts, source_kind, market_cap_usd, fdv_usd, "
            "liquidity_usd, price_usd, volume_m5_usd, volume_h1_usd, price_change_m5_pct, price_change_h1_pct, raw_json"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                int(session_id),
                str(token_address).lower(),
                str(pair_address).lower(),
                int(tracked_at_ts),
                str(source_kind),
                _optional_float(market_cap_usd),
                _optional_float(fdv_usd),
                _optional_float(liquidity_usd),
                _optional_float(price_usd),
                _optional_float(volume_m5_usd),
                _optional_float(volume_h1_usd),
                _optional_float(price_change_m5_pct),
                _optional_float(price_change_h1_pct),
                json.dumps(raw or {}, ensure_ascii=False),
            ),
        )
        session = self.get_session(int(session_id))
        if (
            session["session_baseline_market_cap_usd"] is None
            and market_cap_usd is not None
            and int(tracked_at_ts) >= int(session["first_seen_at"])
            and int(tracked_at_ts) <= int(session["first_seen_at"]) + FIRST_CYCLE_SECONDS
        ):
            self.db.execute(
                "UPDATE tracked_sessions SET session_baseline_ts=?, session_baseline_market_cap_usd=? WHERE session_id=?",
                (int(tracked_at_ts), _optional_float(market_cap_usd), int(session_id)),
            )
        self.db.commit()

    def record_strategy_alert(
        self,
        *,
        session_id: int,
        strategy_name: str,
        token_address: str,
        pair_address: str,
        alert_emitted_at: int,
        alert_market_cap_usd: float,
        alert_price_usd: float | None,
        decision_context: dict[str, Any],
    ) -> dict[str, Any]:
        cursor = self.db.execute(
            "INSERT INTO strategy_alerts("
            "session_id, strategy_name, token_address, pair_address, alert_emitted_at, alert_market_cap_usd, alert_price_usd, decision_context_json"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                int(session_id),
                str(strategy_name),
                str(token_address).lower(),
                str(pair_address).lower(),
                int(alert_emitted_at),
                float(alert_market_cap_usd),
                _optional_float(alert_price_usd),
                json.dumps(decision_context or {}, ensure_ascii=False),
            ),
        )
        self.db.execute(
            "UPDATE tracked_sessions SET latest_emitted_alert_at=? WHERE session_id=?",
            (int(alert_emitted_at), int(session_id)),
        )
        self.db.commit()
        return self.get_alert(int(cursor.lastrowid))

    def refresh_alert_evaluation(self, *, alert_id: int, current_ts: int) -> dict[str, Any]:
        alert = self.get_alert(int(alert_id))
        if alert is None:
            raise ValueError(f"alert not found: {alert_id}")
        session = self.get_session(int(alert["session_id"]))
        if session is None:
            raise ValueError(f"session not found: {alert['session_id']}")
        start_ts = int(alert["alert_emitted_at"])
        first_seen_at = int(session["first_seen_at"])
        baseline_mc = float(alert["alert_market_cap_usd"])
        one_hour_end_ts = first_seen_at + ONE_HOUR_SECONDS
        six_hour_end_ts = first_seen_at + SIX_HOUR_SECONDS
        peak_1h_mc, peak_1h_ts = self._peak_market_cap(
            session_id=int(alert["session_id"]),
            start_ts=start_ts,
            end_ts=min(int(current_ts), one_hour_end_ts),
            baseline_ts=start_ts,
            baseline_market_cap_usd=baseline_mc,
        )
        first_100k_mc, first_100k_ts = self._first_market_cap_crossing(
            session_id=int(alert["session_id"]),
            start_ts=start_ts,
            end_ts=min(int(current_ts), one_hour_end_ts),
            baseline_ts=start_ts,
            baseline_market_cap_usd=baseline_mc,
            threshold_market_cap_usd=GOLD_MARKET_CAP_USD,
        )
        peak_6h_mc, peak_6h_ts = self._peak_market_cap(
            session_id=int(alert["session_id"]),
            start_ts=start_ts,
            end_ts=min(int(current_ts), six_hour_end_ts),
            baseline_ts=start_ts,
            baseline_market_cap_usd=baseline_mc,
        )
        gain_1h = _gain_pct(baseline_mc, peak_1h_mc)
        gain_6h = _gain_pct(baseline_mc, peak_6h_mc)
        status, is_hit = self._alert_status(
            current_ts=int(current_ts),
            one_hour_end_ts=one_hour_end_ts,
            six_hour_end_ts=six_hour_end_ts,
            first_100k_ts_1h=first_100k_ts,
            peak_1h_mc=peak_1h_mc,
            gain_1h=gain_1h,
            gain_6h=gain_6h,
        )
        self.db.execute(
            "INSERT INTO alert_evaluations("
            "alert_id, session_id, alert_emitted_at, first_market_cap_100k_usd_1h, first_market_cap_100k_ts_1h, "
            "peak_market_cap_usd_1h, peak_market_cap_ts_1h, gain_pct_1h, "
            "peak_market_cap_usd_6h, peak_market_cap_ts_6h, gain_pct_6h, outcome_status, is_hit, evaluated_at_ts"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(alert_id) DO UPDATE SET "
            "first_market_cap_100k_usd_1h=excluded.first_market_cap_100k_usd_1h, "
            "first_market_cap_100k_ts_1h=excluded.first_market_cap_100k_ts_1h, "
            "peak_market_cap_usd_1h=excluded.peak_market_cap_usd_1h, "
            "peak_market_cap_ts_1h=excluded.peak_market_cap_ts_1h, "
            "gain_pct_1h=excluded.gain_pct_1h, "
            "peak_market_cap_usd_6h=excluded.peak_market_cap_usd_6h, "
            "peak_market_cap_ts_6h=excluded.peak_market_cap_ts_6h, "
            "gain_pct_6h=excluded.gain_pct_6h, "
            "outcome_status=excluded.outcome_status, "
            "is_hit=excluded.is_hit, "
            "evaluated_at_ts=excluded.evaluated_at_ts",
            (
                int(alert_id),
                int(alert["session_id"]),
                start_ts,
                first_100k_mc,
                first_100k_ts,
                peak_1h_mc,
                peak_1h_ts,
                gain_1h,
                peak_6h_mc,
                peak_6h_ts,
                gain_6h,
                status,
                1 if is_hit else 0,
                int(current_ts),
            ),
        )
        self.db.commit()
        return self.get_alert_evaluation(int(alert_id))

    def refresh_session_gold_outcome(self, *, session_id: int, current_ts: int) -> dict[str, Any]:
        session = self.get_session(int(session_id))
        if session is None:
            raise ValueError(f"session not found: {session_id}")
        first_seen_at = int(session["first_seen_at"])
        baseline_ts = session["session_baseline_ts"]
        baseline_mc = session["session_baseline_market_cap_usd"]

        if baseline_ts is None or baseline_mc is None:
            status = "unqualified_missing_baseline_market_cap" if int(current_ts) >= first_seen_at + SIX_HOUR_SECONDS else "pending_1h"
            payload = {
                "session_id": int(session_id),
                "token_address": session["token_address"],
                "first_seen_at": first_seen_at,
                "session_baseline_ts": None,
                "session_baseline_market_cap_usd": None,
                "peak_market_cap_usd_1h": None,
                "peak_market_cap_ts_1h": None,
                "gain_pct_1h": 0.0,
                "peak_market_cap_usd_6h": None,
                "peak_market_cap_ts_6h": None,
                "gain_pct_6h": 0.0,
                "qualification_path": "",
                "decisive_qualification_ts": None,
                "qualifies_gold_dog": False,
                "outcome_status": status,
                "evaluated_at_ts": int(current_ts),
            }
            self._upsert_session_gold_outcome(payload)
            return self.get_session_gold_outcome(int(session_id))

        baseline_ts = int(baseline_ts)
        baseline_mc = float(baseline_mc)
        peak_1h_mc, peak_1h_ts = self._peak_market_cap(
            session_id=int(session_id),
            start_ts=first_seen_at,
            end_ts=min(int(current_ts), first_seen_at + ONE_HOUR_SECONDS),
            baseline_ts=baseline_ts,
            baseline_market_cap_usd=baseline_mc,
        )
        peak_6h_mc, peak_6h_ts = self._peak_market_cap(
            session_id=int(session_id),
            start_ts=first_seen_at,
            end_ts=min(int(current_ts), first_seen_at + SIX_HOUR_SECONDS),
            baseline_ts=baseline_ts,
            baseline_market_cap_usd=baseline_mc,
        )
        gain_1h = _gain_pct(baseline_mc, peak_1h_mc)
        gain_6h = _gain_pct(baseline_mc, peak_6h_mc)
        _, first_100k_ts = self._first_market_cap_crossing(
            session_id=int(session_id),
            start_ts=first_seen_at,
            end_ts=min(int(current_ts), first_seen_at + ONE_HOUR_SECONDS),
            baseline_ts=baseline_ts,
            baseline_market_cap_usd=baseline_mc,
            threshold_market_cap_usd=GOLD_MARKET_CAP_USD,
        )

        status, qualifies, path, decisive_ts = self._session_status(
            current_ts=int(current_ts),
            first_seen_at=first_seen_at,
            first_100k_ts_1h=first_100k_ts,
            peak_1h_mc=peak_1h_mc,
            peak_1h_ts=peak_1h_ts,
            gain_1h=gain_1h,
            peak_6h_ts=peak_6h_ts,
            gain_6h=gain_6h,
        )
        payload = {
            "session_id": int(session_id),
            "token_address": session["token_address"],
            "first_seen_at": first_seen_at,
            "session_baseline_ts": baseline_ts,
            "session_baseline_market_cap_usd": baseline_mc,
            "peak_market_cap_usd_1h": peak_1h_mc,
            "peak_market_cap_ts_1h": peak_1h_ts,
            "gain_pct_1h": gain_1h,
            "peak_market_cap_usd_6h": peak_6h_mc,
            "peak_market_cap_ts_6h": peak_6h_ts,
            "gain_pct_6h": gain_6h,
            "qualification_path": path,
            "decisive_qualification_ts": decisive_ts,
            "qualifies_gold_dog": qualifies,
            "outcome_status": status,
            "evaluated_at_ts": int(current_ts),
        }
        self._upsert_session_gold_outcome(payload)
        return self.get_session_gold_outcome(int(session_id))

    def refresh_severe_miss(self, *, session_id: int) -> dict[str, Any]:
        session = self.get_session(int(session_id))
        if session is None:
            raise ValueError(f"session not found: {session_id}")
        outcome = self.get_session_gold_outcome(int(session_id))
        if outcome is None:
            raise ValueError(f"session gold outcome not found: {session_id}")
        decisive_ts = outcome["decisive_qualification_ts"]
        qualifies = bool(outcome["qualifies_gold_dog"])
        timely_alert = False
        if qualifies and decisive_ts is not None:
            row = self.db.execute(
                "SELECT 1 FROM strategy_alerts WHERE session_id=? AND alert_emitted_at<=? ORDER BY alert_emitted_at ASC LIMIT 1",
                (int(session_id), int(decisive_ts)),
            ).fetchone()
            timely_alert = row is not None
        is_severe_miss = qualifies and not timely_alert
        miss_reason = ""
        if not qualifies:
            miss_reason = "not_gold_dog"
        elif timely_alert:
            miss_reason = "timely_alert_exists"
        else:
            miss_reason = "no_alert_before_decisive_qualification"
        self.db.execute(
            "INSERT INTO severe_misses(session_id, token_address, first_seen_at, decisive_qualification_ts, qualification_path, is_severe_miss, miss_reason, evaluated_at_ts) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "decisive_qualification_ts=excluded.decisive_qualification_ts, "
            "qualification_path=excluded.qualification_path, "
            "is_severe_miss=excluded.is_severe_miss, "
            "miss_reason=excluded.miss_reason, "
            "evaluated_at_ts=excluded.evaluated_at_ts",
            (
                int(session_id),
                session["token_address"],
                int(session["first_seen_at"]),
                decisive_ts,
                str(outcome["qualification_path"] or ""),
                1 if is_severe_miss else 0,
                miss_reason,
                int(outcome["evaluated_at_ts"] or 0),
            ),
        )
        self.db.commit()
        return self.get_severe_miss(int(session_id))

    def session_should_finalize(self, *, session_id: int, current_ts: int) -> bool:
        session = self.get_session(int(session_id))
        if session is None:
            raise ValueError(f"session not found: {session_id}")
        anchor = int(session["latest_emitted_alert_at"]) if session["latest_emitted_alert_at"] is not None else int(session["first_seen_at"])
        return int(current_ts) >= anchor + SIX_HOUR_SECONDS

    def finalize_session(self, *, session_id: int, finalized_at: int) -> None:
        self.db.execute(
            "UPDATE tracked_sessions SET finalized_at=? WHERE session_id=?",
            (int(finalized_at), int(session_id)),
        )
        self.db.commit()

    def set_runtime_state(self, key: str, value: Any) -> None:
        self.db.execute(
            "INSERT INTO runtime_state(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(key), json.dumps(value, ensure_ascii=False)),
        )
        self.db.commit()

    def get_runtime_state(self, key: str) -> Any:
        row = self.db.execute("SELECT value FROM runtime_state WHERE key=?", (str(key),)).fetchone()
        if row is None:
            return None
        return json.loads(row["value"])

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM tracked_sessions WHERE session_id=?", (int(session_id),)).fetchone()
        return dict(row) if row else None

    def get_alert(self, alert_id: int) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM strategy_alerts WHERE alert_id=?", (int(alert_id),)).fetchone()
        if row is None:
            return None
        payload = dict(row)
        payload["decision_context"] = json.loads(payload.pop("decision_context_json") or "{}")
        return payload

    def get_alert_evaluation(self, alert_id: int) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM alert_evaluations WHERE alert_id=?", (int(alert_id),)).fetchone()
        if row is None:
            return None
        payload = dict(row)
        payload["is_hit"] = bool(payload.get("is_hit"))
        return payload

    def get_session_gold_outcome(self, session_id: int) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM session_gold_outcomes WHERE session_id=?", (int(session_id),)).fetchone()
        if row is None:
            return None
        payload = dict(row)
        payload["qualifies_gold_dog"] = bool(payload.get("qualifies_gold_dog"))
        return payload

    def get_severe_miss(self, session_id: int) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM severe_misses WHERE session_id=?", (int(session_id),)).fetchone()
        if row is None:
            return None
        payload = dict(row)
        payload["is_severe_miss"] = bool(payload.get("is_severe_miss"))
        return payload

    def list_active_sessions(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT * FROM tracked_sessions WHERE finalized_at IS NULL ORDER BY first_seen_at ASC, session_id ASC"
        ).fetchall()
        return [dict(row) for row in rows]

    def _active_session_for_token(self, token_address: str) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM tracked_sessions WHERE token_address=? AND finalized_at IS NULL ORDER BY session_id DESC LIMIT 1",
            (str(token_address).lower(),),
        ).fetchone()
        return dict(row) if row else None

    def _peak_market_cap(
        self,
        *,
        session_id: int,
        start_ts: int,
        end_ts: int,
        baseline_ts: int,
        baseline_market_cap_usd: float,
    ) -> tuple[float, int]:
        best_mc = float(baseline_market_cap_usd)
        best_ts = int(baseline_ts)
        if end_ts < start_ts:
            return best_mc, best_ts
        rows = self.db.execute(
            "SELECT tracked_at_ts, market_cap_usd FROM tracked_snapshots "
            "WHERE session_id=? AND tracked_at_ts BETWEEN ? AND ? AND market_cap_usd IS NOT NULL "
            "ORDER BY tracked_at_ts ASC",
            (int(session_id), int(start_ts), int(end_ts)),
        ).fetchall()
        for row in rows:
            market_cap = float(row["market_cap_usd"])
            tracked_at_ts = int(row["tracked_at_ts"])
            if market_cap > best_mc:
                best_mc = market_cap
                best_ts = tracked_at_ts
        return best_mc, best_ts

    def _first_market_cap_crossing(
        self,
        *,
        session_id: int,
        start_ts: int,
        end_ts: int,
        baseline_ts: int,
        baseline_market_cap_usd: float,
        threshold_market_cap_usd: float,
    ) -> tuple[float | None, int | None]:
        if end_ts < start_ts:
            return None, None
        if float(baseline_market_cap_usd) > float(threshold_market_cap_usd):
            return float(baseline_market_cap_usd), int(baseline_ts)
        row = self.db.execute(
            "SELECT tracked_at_ts, market_cap_usd FROM tracked_snapshots "
            "WHERE session_id=? AND tracked_at_ts BETWEEN ? AND ? AND market_cap_usd>? "
            "ORDER BY tracked_at_ts ASC LIMIT 1",
            (int(session_id), int(start_ts), int(end_ts), float(threshold_market_cap_usd)),
        ).fetchone()
        if row is None:
            return None, None
        return float(row["market_cap_usd"]), int(row["tracked_at_ts"])

    def _alert_status(
        self,
        *,
        current_ts: int,
        one_hour_end_ts: int,
        six_hour_end_ts: int,
        first_100k_ts_1h: int | None,
        peak_1h_mc: float,
        gain_1h: float,
        gain_6h: float,
    ) -> tuple[str, bool]:
        crossed_100k_in_1h = first_100k_ts_1h is not None
        if crossed_100k_in_1h and gain_1h >= ONE_HOUR_DOUBLE_GAIN_PCT:
            return "hit_1h", True
        if int(current_ts) < int(one_hour_end_ts):
            return "pending_1h", False
        if not crossed_100k_in_1h:
            return "miss_low_peak_mc", False
        if gain_6h >= SIX_HOUR_FIVE_X_GAIN_PCT:
            return "hit_6h", True
        if int(current_ts) < int(six_hour_end_ts):
            return "pending_6h", False
        return "miss_6h", False

    def _session_status(
        self,
        *,
        current_ts: int,
        first_seen_at: int,
        first_100k_ts_1h: int | None,
        peak_1h_mc: float,
        peak_1h_ts: int,
        gain_1h: float,
        peak_6h_ts: int,
        gain_6h: float,
    ) -> tuple[str, bool, str, int | None]:
        crossed_100k_in_1h = first_100k_ts_1h is not None
        if crossed_100k_in_1h and gain_1h >= ONE_HOUR_DOUBLE_GAIN_PCT:
            return "qualified_1h", True, "1h", int(peak_1h_ts)
        if int(current_ts) < int(first_seen_at) + ONE_HOUR_SECONDS:
            return "pending_1h", False, "", None
        if not crossed_100k_in_1h:
            return "unqualified_6h", False, "", None
        if gain_6h >= SIX_HOUR_FIVE_X_GAIN_PCT:
            return "qualified_6h", True, "6h", int(peak_6h_ts)
        if int(current_ts) < int(first_seen_at) + SIX_HOUR_SECONDS:
            return "pending_6h", False, "", None
        return "unqualified_6h", False, "", None

    def _upsert_session_gold_outcome(self, payload: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO session_gold_outcomes("
            "session_id, token_address, first_seen_at, session_baseline_ts, session_baseline_market_cap_usd, "
            "peak_market_cap_usd_1h, peak_market_cap_ts_1h, gain_pct_1h, peak_market_cap_usd_6h, peak_market_cap_ts_6h, "
            "gain_pct_6h, qualification_path, decisive_qualification_ts, qualifies_gold_dog, outcome_status, evaluated_at_ts"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "session_baseline_ts=excluded.session_baseline_ts, "
            "session_baseline_market_cap_usd=excluded.session_baseline_market_cap_usd, "
            "peak_market_cap_usd_1h=excluded.peak_market_cap_usd_1h, "
            "peak_market_cap_ts_1h=excluded.peak_market_cap_ts_1h, "
            "gain_pct_1h=excluded.gain_pct_1h, "
            "peak_market_cap_usd_6h=excluded.peak_market_cap_usd_6h, "
            "peak_market_cap_ts_6h=excluded.peak_market_cap_ts_6h, "
            "gain_pct_6h=excluded.gain_pct_6h, "
            "qualification_path=excluded.qualification_path, "
            "decisive_qualification_ts=excluded.decisive_qualification_ts, "
            "qualifies_gold_dog=excluded.qualifies_gold_dog, "
            "outcome_status=excluded.outcome_status, "
            "evaluated_at_ts=excluded.evaluated_at_ts",
            (
                int(payload["session_id"]),
                str(payload["token_address"]).lower(),
                int(payload["first_seen_at"]),
                payload["session_baseline_ts"],
                payload["session_baseline_market_cap_usd"],
                payload["peak_market_cap_usd_1h"],
                payload["peak_market_cap_ts_1h"],
                payload["gain_pct_1h"],
                payload["peak_market_cap_usd_6h"],
                payload["peak_market_cap_ts_6h"],
                payload["gain_pct_6h"],
                str(payload["qualification_path"] or ""),
                payload["decisive_qualification_ts"],
                1 if payload["qualifies_gold_dog"] else 0,
                str(payload["outcome_status"]),
                int(payload["evaluated_at_ts"]),
            ),
        )
        self.db.commit()


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _gain_pct(baseline_market_cap_usd: float, peak_market_cap_usd: float) -> float:
    if baseline_market_cap_usd <= 0 or peak_market_cap_usd <= 0:
        return 0.0
    return round(((float(peak_market_cap_usd) / float(baseline_market_cap_usd)) - 1.0) * 100.0, 6)
