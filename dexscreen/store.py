from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from dexscreen.store_alert_outcomes import AlertOutcomeStoreMixin
from dexscreen.store_forward_audits import ForwardAuditStoreMixin
from dexscreen.store_market_cap_outcomes import MarketCapOutcomeMixin
from dexscreen.store_outcome_stats import _max_optional_int, _optional_int


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _optional_bool_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return 1 if int(value) else 0
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return 1
    if text in {"0", "false", "no", "n", "off"}:
        return 0
    return None


class DexscreenStore(MarketCapOutcomeMixin, ForwardAuditStoreMixin, AlertOutcomeStoreMixin):
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path, timeout=30.0)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA busy_timeout=30000")
        self._init_schema()

    def _init_schema(self) -> None:
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS pools ("
            "chain TEXT NOT NULL, dex TEXT NOT NULL, version TEXT, pool_address TEXT PRIMARY KEY, "
            "token0 TEXT NOT NULL, token1 TEXT NOT NULL, base_token TEXT, quote_token TEXT, "
            "created_block INTEGER NOT NULL DEFAULT 0, created_ts INTEGER NOT NULL DEFAULT 0, "
            'raw_json TEXT NOT NULL DEFAULT "{}"'
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS snapshots ("
            "pool_address TEXT NOT NULL, ts INTEGER NOT NULL, token_address TEXT, symbol TEXT, token_name TEXT, "
            "price_usd REAL NOT NULL, market_cap_usd REAL, fdv_usd REAL, liquidity_usd REAL, "
            "volume_m5_usd REAL, volume_h1_usd REAL, price_change_m5_pct REAL, price_change_h1_pct REAL, "
            "price_change_h6_pct REAL, "
            "tx_buys_m5 INTEGER, tx_sells_m5 INTEGER, normalized_total_supply REAL, "
            'raw_json TEXT NOT NULL DEFAULT "{}", PRIMARY KEY (pool_address, ts)'
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS alerts ("
            "detector TEXT NOT NULL, pool_address TEXT NOT NULL, token_address TEXT NOT NULL, trigger_ts INTEGER NOT NULL, "
            "market_cap_usd REAL, payload_json TEXT NOT NULL DEFAULT '{}', "
            "PRIMARY KEY (detector, pool_address, trigger_ts)"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS alert_outcomes ("
            "detector TEXT NOT NULL, pool_address TEXT NOT NULL, trigger_ts INTEGER NOT NULL, "
            "window_end_ts INTEGER NOT NULL, status TEXT NOT NULL, success INTEGER NOT NULL DEFAULT 0, "
            "peak_market_cap_usd REAL, peak_market_cap_ts INTEGER, gain_pct REAL, evaluated_at_ts INTEGER NOT NULL, "
            "holder_count INTEGER, gold_dog_success INTEGER NOT NULL DEFAULT 0, gold_dog_status TEXT NOT NULL DEFAULT '', "
            "window_end_ts_6h INTEGER, status_6h TEXT NOT NULL DEFAULT '', success_6h INTEGER NOT NULL DEFAULT 0, "
            "peak_market_cap_usd_6h REAL, peak_market_cap_ts_6h INTEGER, gain_pct_6h REAL, "
            "evaluated_at_ts_6h INTEGER NOT NULL DEFAULT 0, gold_dog_success_6h INTEGER NOT NULL DEFAULT 0, "
            "gold_dog_status_6h TEXT NOT NULL DEFAULT '', "
            "PRIMARY KEY (detector, pool_address, trigger_ts)"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS forward_audits ("
            "action TEXT NOT NULL, pool_address TEXT NOT NULL, token_address TEXT NOT NULL, trigger_ts INTEGER NOT NULL, "
            "market_cap_usd REAL, payload_json TEXT NOT NULL DEFAULT '{}', "
            "PRIMARY KEY (action, pool_address, trigger_ts)"
            ")"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS forward_audit_outcomes ("
            "action TEXT NOT NULL, pool_address TEXT NOT NULL, trigger_ts INTEGER NOT NULL, "
            "window_end_ts INTEGER NOT NULL, status TEXT NOT NULL, success INTEGER NOT NULL DEFAULT 0, "
            "peak_market_cap_usd REAL, peak_market_cap_ts INTEGER, gain_pct REAL, evaluated_at_ts INTEGER NOT NULL, "
            "holder_count INTEGER, gold_dog_success INTEGER NOT NULL DEFAULT 0, gold_dog_status TEXT NOT NULL DEFAULT '', "
            "window_end_ts_6h INTEGER, status_6h TEXT NOT NULL DEFAULT '', success_6h INTEGER NOT NULL DEFAULT 0, "
            "peak_market_cap_usd_6h REAL, peak_market_cap_ts_6h INTEGER, gain_pct_6h REAL, "
            "evaluated_at_ts_6h INTEGER NOT NULL DEFAULT 0, gold_dog_success_6h INTEGER NOT NULL DEFAULT 0, "
            "gold_dog_status_6h TEXT NOT NULL DEFAULT '', "
            "PRIMARY KEY (action, pool_address, trigger_ts)"
            ")"
        )
        self._ensure_column("snapshots", "price_change_h6_pct", "REAL")
        self._ensure_column("snapshots", "holder_count", "INTEGER")
        self._ensure_column("snapshots", "kols", "INTEGER")
        self._ensure_column("snapshots", "kol_hold_count", "INTEGER")
        self._ensure_column("snapshots", "smart_wallet_count", "INTEGER")
        self._ensure_column("snapshots", "report_priority_score", "INTEGER")
        self._ensure_column("snapshots", "has_kol_holders", "INTEGER")
        self._ensure_column("snapshots", "debot_status", "TEXT")
        self._ensure_column("snapshots", "debot_url", "TEXT")
        self._ensure_column("alert_outcomes", "holder_count", "INTEGER")
        self._ensure_column("alert_outcomes", "gold_dog_success", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("alert_outcomes", "gold_dog_status", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("alert_outcomes", "window_end_ts_6h", "INTEGER")
        self._ensure_column("alert_outcomes", "status_6h", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("alert_outcomes", "success_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("alert_outcomes", "peak_market_cap_usd_6h", "REAL")
        self._ensure_column("alert_outcomes", "peak_market_cap_ts_6h", "INTEGER")
        self._ensure_column("alert_outcomes", "gain_pct_6h", "REAL")
        self._ensure_column("alert_outcomes", "evaluated_at_ts_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("alert_outcomes", "gold_dog_success_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("alert_outcomes", "gold_dog_status_6h", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("forward_audit_outcomes", "window_end_ts_6h", "INTEGER")
        self._ensure_column("forward_audit_outcomes", "status_6h", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("forward_audit_outcomes", "success_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("forward_audit_outcomes", "peak_market_cap_usd_6h", "REAL")
        self._ensure_column("forward_audit_outcomes", "peak_market_cap_ts_6h", "INTEGER")
        self._ensure_column("forward_audit_outcomes", "gain_pct_6h", "REAL")
        self._ensure_column("forward_audit_outcomes", "evaluated_at_ts_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("forward_audit_outcomes", "gold_dog_success_6h", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("forward_audit_outcomes", "gold_dog_status_6h", "TEXT NOT NULL DEFAULT ''")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_lower_token_ts "
            "ON snapshots(lower(token_address), ts)"
        )
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_lower_token_market_cap "
            "ON snapshots(lower(token_address), market_cap_usd DESC, ts)"
        )
        self._backfill_snapshot_holder_context()
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS idx_alerts_lower_token_detector_ts "
            "ON alerts(lower(token_address), detector, trigger_ts)"
        )
        self.db.commit()

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        columns = {str(row["name"]) for row in self.db.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def set_state(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO state(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.db.commit()

    def get_state(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def upsert_pools(self, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            self.db.execute(
                "INSERT INTO pools(chain, dex, version, pool_address, token0, token1, base_token, quote_token, created_block, created_ts, raw_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(pool_address) DO UPDATE SET "
                "chain=excluded.chain, dex=excluded.dex, version=excluded.version, token0=excluded.token0, token1=excluded.token1, "
                "base_token=COALESCE(pools.base_token, excluded.base_token), quote_token=COALESCE(pools.quote_token, excluded.quote_token), "
                "created_block=CASE WHEN pools.created_block > 0 THEN pools.created_block ELSE excluded.created_block END, "
                "created_ts=CASE WHEN pools.created_ts > 0 THEN pools.created_ts ELSE excluded.created_ts END, "
                "raw_json=excluded.raw_json",
                (
                    row["chain"],
                    row["dex"],
                    row.get("version"),
                    row["pool_address"].lower(),
                    row["token0"].lower(),
                    row["token1"].lower(),
                    (row.get("base_token") or "").lower() or None,
                    (row.get("quote_token") or "").lower() or None,
                    int(row.get("created_block") or 0),
                    int(row.get("created_ts") or 0),
                    json.dumps(row.get("raw") or {}, ensure_ascii=False),
                ),
            )
        self.db.commit()

    def pool_exists(self, pool_address: str) -> bool:
        row = self.db.execute(
            "SELECT 1 FROM pools WHERE pool_address=?",
            (pool_address.lower(),),
        ).fetchone()
        return row is not None

    def list_pools(self) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM pools ORDER BY created_block ASC, pool_address ASC").fetchall()
        return [dict(r) for r in rows]

    def insert_snapshot(
        self,
        *,
        pool_address: str,
        ts: int,
        token_address: str,
        symbol: str,
        token_name: str,
        price_usd: float,
        market_cap_usd: float | None,
        fdv_usd: float | None,
        liquidity_usd: float | None,
        volume_m5_usd: float | None,
        volume_h1_usd: float | None,
        price_change_m5_pct: float | None,
        price_change_h1_pct: float | None,
        tx_buys_m5: int | None,
        tx_sells_m5: int | None,
        normalized_total_supply: float | None,
        raw: dict[str, Any],
        price_change_h6_pct: float | None = None,
    ) -> None:
        holder_count = _optional_int(raw.get("holder_count")) if isinstance(raw, dict) else None
        kols = _optional_int(raw.get("kols")) if isinstance(raw, dict) else None
        kol_hold_count = _optional_int(raw.get("kol_hold_count")) if isinstance(raw, dict) else None
        smart_wallet_count = _optional_int(raw.get("smart_wallet_count")) if isinstance(raw, dict) else None
        report_priority_score = _optional_int(raw.get("report_priority_score")) if isinstance(raw, dict) else None
        has_kol_holders = _optional_bool_int(raw.get("has_kol_holders")) if isinstance(raw, dict) else None
        debot_status = _optional_text(raw.get("debot_status")) if isinstance(raw, dict) else None
        debot_url = _optional_text(raw.get("debot_url")) if isinstance(raw, dict) else None
        self.db.execute(
            "INSERT OR REPLACE INTO snapshots("
            "pool_address, ts, token_address, symbol, token_name, price_usd, market_cap_usd, fdv_usd, liquidity_usd, "
            "volume_m5_usd, volume_h1_usd, price_change_m5_pct, price_change_h1_pct, price_change_h6_pct, "
            "tx_buys_m5, tx_sells_m5, normalized_total_supply, raw_json, holder_count, kols, kol_hold_count, "
            "smart_wallet_count, report_priority_score, has_kol_holders, debot_status, debot_url"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pool_address.lower(),
                int(ts),
                token_address.lower(),
                symbol,
                token_name,
                float(price_usd),
                market_cap_usd,
                fdv_usd,
                liquidity_usd,
                volume_m5_usd,
                volume_h1_usd,
                price_change_m5_pct,
                price_change_h1_pct,
                price_change_h6_pct,
                tx_buys_m5,
                tx_sells_m5,
                normalized_total_supply,
                json.dumps(raw or {}, ensure_ascii=False),
                holder_count,
                kols,
                kol_hold_count,
                smart_wallet_count,
                report_priority_score,
                has_kol_holders,
                debot_status,
                debot_url,
            ),
        )
        self.db.commit()

    def find_latest_snapshot_in_window(self, *, pool_address: str, min_ts: int, max_ts: int) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT 1",
            (pool_address.lower(), int(min_ts), int(max_ts)),
        ).fetchone()
        return dict(row) if row else None

    def find_peak_market_cap_in_window(self, *, pool_address: str, min_ts: int, max_ts: int) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT ts, market_cap_usd FROM snapshots "
            "WHERE pool_address=? AND ts BETWEEN ? AND ? AND market_cap_usd IS NOT NULL "
            "ORDER BY market_cap_usd DESC, ts ASC LIMIT 1",
            (pool_address.lower(), int(min_ts), int(max_ts)),
        ).fetchone()
        return dict(row) if row else None

    def find_max_holder_count_in_window(self, *, pool_address: str, min_ts: int, max_ts: int) -> int | None:
        rows = self.db.execute(
            "SELECT holder_count, raw_json FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ?",
            (pool_address.lower(), int(min_ts), int(max_ts)),
        ).fetchall()
        max_holder_count: int | None = None
        for row in rows:
            max_holder_count = _max_optional_int(max_holder_count, _optional_int(row["holder_count"]))
            if max_holder_count is not None and row["holder_count"] is not None:
                continue
            try:
                raw = json.loads(row["raw_json"] or "{}")
            except json.JSONDecodeError:
                continue
            if not isinstance(raw, dict):
                continue
            max_holder_count = _max_optional_int(max_holder_count, _optional_int(raw.get("holder_count")))
        return max_holder_count

    def _backfill_snapshot_holder_context(self) -> None:
        rows = self.db.execute(
            "SELECT pool_address, ts, raw_json, holder_count, kols, kol_hold_count, smart_wallet_count, "
            "report_priority_score, has_kol_holders, debot_status, debot_url "
            "FROM snapshots "
            "WHERE holder_count IS NULL OR kols IS NULL OR kol_hold_count IS NULL OR smart_wallet_count IS NULL "
            "OR report_priority_score IS NULL OR has_kol_holders IS NULL OR debot_status IS NULL OR debot_url IS NULL"
        ).fetchall()
        updated = False
        for row in rows:
            try:
                raw = json.loads(row["raw_json"] or "{}")
            except json.JSONDecodeError:
                continue
            if not isinstance(raw, dict):
                continue
            holder_count = _optional_int(row["holder_count"])
            if holder_count is None:
                holder_count = _optional_int(raw.get("holder_count"))
            kols = _optional_int(row["kols"])
            if kols is None:
                kols = _optional_int(raw.get("kols"))
            kol_hold_count = _optional_int(row["kol_hold_count"])
            if kol_hold_count is None:
                kol_hold_count = _optional_int(raw.get("kol_hold_count"))
            smart_wallet_count = _optional_int(row["smart_wallet_count"])
            if smart_wallet_count is None:
                smart_wallet_count = _optional_int(raw.get("smart_wallet_count"))
            report_priority_score = _optional_int(row["report_priority_score"])
            if report_priority_score is None:
                report_priority_score = _optional_int(raw.get("report_priority_score"))
            has_kol_holders = _optional_bool_int(row["has_kol_holders"])
            if has_kol_holders is None:
                has_kol_holders = _optional_bool_int(raw.get("has_kol_holders"))
            debot_status = _optional_text(row["debot_status"])
            if debot_status is None:
                debot_status = _optional_text(raw.get("debot_status"))
            debot_url = _optional_text(row["debot_url"])
            if debot_url is None:
                debot_url = _optional_text(raw.get("debot_url"))
            if (
                holder_count is None
                and kols is None
                and kol_hold_count is None
                and smart_wallet_count is None
                and report_priority_score is None
                and has_kol_holders is None
                and debot_status is None
                and debot_url is None
            ):
                continue
            self.db.execute(
                "UPDATE snapshots SET holder_count=?, kols=?, kol_hold_count=?, smart_wallet_count=?, "
                "report_priority_score=?, has_kol_holders=?, debot_status=?, debot_url=? "
                "WHERE pool_address=? AND ts=?",
                (
                    holder_count,
                    kols,
                    kol_hold_count,
                    smart_wallet_count,
                    report_priority_score,
                    has_kol_holders,
                    debot_status,
                    debot_url,
                    str(row["pool_address"]).lower(),
                    int(row["ts"]),
                ),
            )
            updated = True
        if updated:
            self.db.commit()

    def should_emit_alert(self, *, detector: str, pool_address: str, trigger_ts: int, cooldown_seconds: int) -> bool:
        row = self.db.execute(
            "SELECT MAX(trigger_ts) AS last_ts FROM alerts WHERE detector=? AND pool_address=?",
            (detector, pool_address.lower()),
        ).fetchone()
        last_ts = int(row["last_ts"]) if row and row["last_ts"] is not None else None
        return last_ts is None or (int(trigger_ts) - last_ts) >= int(cooldown_seconds)

    def record_alert(
        self,
        *,
        detector: str,
        pool_address: str,
        token_address: str,
        trigger_ts: int,
        market_cap_usd: float | None,
        payload: dict[str, Any],
    ) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO alerts(detector, pool_address, token_address, trigger_ts, market_cap_usd, payload_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                detector,
                pool_address.lower(),
                token_address.lower(),
                int(trigger_ts),
                market_cap_usd,
                json.dumps(payload or {}, ensure_ascii=False),
            ),
        )
        self.db.commit()

    def get_latest_alert(self, *, pool_address: str) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM alerts WHERE pool_address=? ORDER BY trigger_ts DESC LIMIT 1",
            (pool_address.lower(),),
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

    def get_latest_alert_for_token(self, *, token_address: str, detector: str | None = None) -> dict[str, Any] | None:
        token = str(token_address or "").strip().lower()
        if not token:
            return None
        if detector:
            row = self.db.execute(
                "SELECT * FROM alerts WHERE lower(token_address)=? AND detector=? ORDER BY trigger_ts DESC LIMIT 1",
                (token, str(detector)),
            ).fetchone()
        else:
            row = self.db.execute(
                "SELECT * FROM alerts WHERE lower(token_address)=? ORDER BY trigger_ts DESC LIMIT 1",
                (token,),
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
