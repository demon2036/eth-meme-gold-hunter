from __future__ import annotations

import json
from typing import Any

from dexscreen.store_outcome_stats import (
    _empty_outcome_stats,
    _finalize_outcome_stats,
    _record_outcome_stats,
)


class ForwardAuditStoreMixin:
    def record_forward_audit(
        self,
        *,
        action: str,
        pool_address: str,
        token_address: str,
        trigger_ts: int,
        market_cap_usd: float | None,
        payload: dict[str, Any],
    ) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO forward_audits(action, pool_address, token_address, trigger_ts, market_cap_usd, payload_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(action),
                pool_address.lower(),
                token_address.lower(),
                int(trigger_ts),
                market_cap_usd,
                json.dumps(payload or {}, ensure_ascii=False),
            ),
        )
        self.db.commit()

    def get_latest_forward_audit(
        self,
        *,
        pool_address: str,
        action: str | None = None,
    ) -> dict[str, Any] | None:
        if action:
            row = self.db.execute(
                "SELECT * FROM forward_audits WHERE pool_address=? AND action=? ORDER BY trigger_ts DESC LIMIT 1",
                (pool_address.lower(), str(action)),
            ).fetchone()
        else:
            row = self.db.execute(
                "SELECT * FROM forward_audits WHERE pool_address=? ORDER BY trigger_ts DESC LIMIT 1",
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

    def get_earliest_forward_audit(
        self,
        *,
        pool_address: str,
        action: str | None = None,
    ) -> dict[str, Any] | None:
        if action:
            row = self.db.execute(
                "SELECT * FROM forward_audits WHERE pool_address=? AND action=? ORDER BY trigger_ts ASC LIMIT 1",
                (pool_address.lower(), str(action)),
            ).fetchone()
        else:
            row = self.db.execute(
                "SELECT * FROM forward_audits WHERE pool_address=? ORDER BY trigger_ts ASC LIMIT 1",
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

    def refresh_forward_audit_outcome(
        self,
        *,
        action: str,
        pool_address: str,
        trigger_ts: int,
        current_ts: int,
        window_seconds: int = 3600,
        success_gain_pct: float = 100.0,
    ) -> dict[str, Any] | None:
        audit = self.db.execute(
            "SELECT * FROM forward_audits WHERE action=? AND pool_address=? AND trigger_ts=?",
            (str(action), pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if audit is None:
            return None
        outcome = self._calculate_market_cap_outcome(
            pool_address=pool_address,
            trigger_ts=trigger_ts,
            current_ts=current_ts,
            alert_market_cap=float(audit["market_cap_usd"] or 0.0),
            payload_json=str(audit["payload_json"] or "{}"),
            window_seconds=window_seconds,
            success_gain_pct=success_gain_pct,
        )
        self.db.execute(
            "INSERT INTO forward_audit_outcomes("
            "action, pool_address, trigger_ts, window_end_ts, status, success, "
            "peak_market_cap_usd, peak_market_cap_ts, gain_pct, evaluated_at_ts, "
            "holder_count, gold_dog_success, gold_dog_status"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(action, pool_address, trigger_ts) DO UPDATE SET "
            "window_end_ts=excluded.window_end_ts, status=excluded.status, success=excluded.success, "
            "peak_market_cap_usd=excluded.peak_market_cap_usd, peak_market_cap_ts=excluded.peak_market_cap_ts, "
            "gain_pct=excluded.gain_pct, evaluated_at_ts=excluded.evaluated_at_ts, "
            "holder_count=excluded.holder_count, gold_dog_success=excluded.gold_dog_success, "
            "gold_dog_status=excluded.gold_dog_status",
            (
                str(action),
                pool_address.lower(),
                int(trigger_ts),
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
            ),
        )
        self.db.commit()
        return {"action": str(action), "pool_address": pool_address.lower(), "trigger_ts": int(trigger_ts), **outcome}

    def refresh_forward_audit_outcome_6h(
        self,
        *,
        action: str,
        pool_address: str,
        trigger_ts: int,
        current_ts: int,
        window_seconds: int = 21600,
        success_gain_pct: float = 100.0,
    ) -> dict[str, Any] | None:
        audit = self.db.execute(
            "SELECT * FROM forward_audits WHERE action=? AND pool_address=? AND trigger_ts=?",
            (str(action), pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if audit is None:
            return None

        existing = self.db.execute(
            "SELECT * FROM forward_audit_outcomes WHERE action=? AND pool_address=? AND trigger_ts=?",
            (str(action), pool_address.lower(), int(trigger_ts)),
        ).fetchone()
        if existing is None or str(existing["status"] or "") not in {"hit_100", "miss_100"}:
            self.refresh_forward_audit_outcome(
                action=action,
                pool_address=pool_address,
                trigger_ts=trigger_ts,
                current_ts=current_ts,
                success_gain_pct=success_gain_pct,
            )
            if existing is None:
                existing = self.db.execute(
                    "SELECT * FROM forward_audit_outcomes WHERE action=? AND pool_address=? AND trigger_ts=?",
                    (str(action), pool_address.lower(), int(trigger_ts)),
                ).fetchone()
        if existing is not None and str(existing["status_6h"] or "") == "pending_6h":
            evaluated_at_ts = int(existing["evaluated_at_ts_6h"] or 0)
            window_end_ts = int(existing["window_end_ts_6h"] or (int(trigger_ts) + int(window_seconds)))
            if evaluated_at_ts > 0 and int(current_ts) < window_end_ts:
                latest = self.find_latest_snapshot_in_window(
                    pool_address=pool_address,
                    min_ts=evaluated_at_ts + 1,
                    max_ts=min(int(current_ts), window_end_ts),
                )
                if latest is None:
                    return {
                        "action": str(action),
                        "pool_address": pool_address.lower(),
                        "trigger_ts": int(trigger_ts),
                        "window_end_ts": window_end_ts,
                        "status": str(existing["status_6h"] or ""),
                        "success": bool(existing["success_6h"]),
                        "peak_market_cap_usd": float(existing["peak_market_cap_usd_6h"] or 0.0),
                        "peak_market_cap_ts": int(existing["peak_market_cap_ts_6h"] or 0),
                        "gain_pct": float(existing["gain_pct_6h"] or 0.0),
                        "evaluated_at_ts": evaluated_at_ts,
                        "holder_count": existing["holder_count"],
                        "gold_dog_success": bool(existing["gold_dog_success_6h"]),
                        "gold_dog_status": str(existing["gold_dog_status_6h"] or ""),
                    }
        outcome = self._calculate_market_cap_outcome(
            pool_address=pool_address,
            trigger_ts=trigger_ts,
            current_ts=current_ts,
            alert_market_cap=float(audit["market_cap_usd"] or 0.0),
            payload_json=str(audit["payload_json"] or "{}"),
            window_seconds=int(window_seconds),
            success_gain_pct=float(success_gain_pct),
            pending_status="pending_6h",
        )
        self.db.execute(
            "UPDATE forward_audit_outcomes SET "
            "window_end_ts_6h=?, status_6h=?, success_6h=?, peak_market_cap_usd_6h=?, "
            "peak_market_cap_ts_6h=?, gain_pct_6h=?, evaluated_at_ts_6h=?, "
            "holder_count=?, gold_dog_success_6h=?, gold_dog_status_6h=? "
            "WHERE action=? AND pool_address=? AND trigger_ts=?",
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
                str(action),
                pool_address.lower(),
                int(trigger_ts),
            ),
        )
        self.db.commit()
        return {"action": str(action), "pool_address": pool_address.lower(), "trigger_ts": int(trigger_ts), **outcome}

    def summarize_forward_audits(
        self,
        *,
        current_ts: int,
        window_seconds: int = 3600,
        success_gain_pct: float = 100.0,
    ) -> dict[str, Any]:
        audit_rows = self.db.execute(
            "SELECT action, pool_address, trigger_ts FROM forward_audits ORDER BY trigger_ts ASC"
        ).fetchall()
        outcome_rows = self.db.execute("SELECT * FROM forward_audit_outcomes").fetchall()
        outcomes_by_key = {
            (str(row["action"] or ""), str(row["pool_address"] or ""), int(row["trigger_ts"] or 0)): row
            for row in outcome_rows
        }
        summary = _empty_outcome_stats()
        summary_6h = _empty_outcome_stats()
        by_action: dict[str, dict[str, Any]] = {}
        by_action_6h: dict[str, dict[str, Any]] = {}
        for row in audit_rows:
            action = str(row["action"] or "")
            pool_address = str(row["pool_address"] or "")
            trigger_ts = int(row["trigger_ts"] or 0)
            existing = outcomes_by_key.get((action, pool_address, trigger_ts))
            if existing is not None and str(existing["status"] or "") in {"hit_100", "miss_100"}:
                outcome = {
                    "status": str(existing["status"] or ""),
                    "gold_dog_success": bool(existing["gold_dog_success"]),
                }
            else:
                outcome = self.refresh_forward_audit_outcome(
                    action=action,
                    pool_address=pool_address,
                    trigger_ts=trigger_ts,
                    current_ts=int(current_ts),
                    window_seconds=int(window_seconds),
                    success_gain_pct=float(success_gain_pct),
                )
            status = str((outcome or {}).get("status") or "pending_1h")
            gold_dog_success = bool((outcome or {}).get("gold_dog_success"))
            _record_outcome_stats(summary, status=status, gold_dog_success=gold_dog_success)
            action_stats = by_action.setdefault(action, _empty_outcome_stats())
            _record_outcome_stats(action_stats, status=status, gold_dog_success=gold_dog_success)
            if existing is not None and str(existing["status_6h"] or "") in {"hit_100", "miss_100"}:
                outcome_6h = {
                    "status": str(existing["status_6h"] or ""),
                    "gold_dog_success": bool(existing["gold_dog_success_6h"]),
                }
            else:
                outcome_6h = self.refresh_forward_audit_outcome_6h(
                    action=action,
                    pool_address=pool_address,
                    trigger_ts=trigger_ts,
                    current_ts=int(current_ts),
                    success_gain_pct=float(success_gain_pct),
                )
            status_6h = str((outcome_6h or {}).get("status") or "pending_6h")
            gold_dog_success_6h = bool((outcome_6h or {}).get("gold_dog_success"))
            _record_outcome_stats(summary_6h, status=status_6h, gold_dog_success=gold_dog_success_6h)
            action_stats_6h = by_action_6h.setdefault(action, _empty_outcome_stats())
            _record_outcome_stats(action_stats_6h, status=status_6h, gold_dog_success=gold_dog_success_6h)
        return {
            **_finalize_outcome_stats(summary),
            "by_action": {key: _finalize_outcome_stats(value) for key, value in by_action.items()},
            "six_hour": {
                **_finalize_outcome_stats(summary_6h),
                "by_action": {key: _finalize_outcome_stats(value) for key, value in by_action_6h.items()},
            },
        }
