from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

from dexscreen.live_monitor_promotions import PRE_HOLDER_DETECTOR


DEFAULT_LOOKBACK_SEC = 6 * 3600


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [str(row["name"]) for row in rows]


def _row_exists(
    conn: sqlite3.Connection,
    *,
    table: str,
    where_sql: str,
    params: tuple[object, ...],
) -> bool:
    row = conn.execute(f"SELECT 1 FROM {table} WHERE {where_sql} LIMIT 1", params).fetchone()
    return row is not None


def _insert_or_replace_row(
    conn: sqlite3.Connection,
    *,
    table: str,
    row: sqlite3.Row,
    columns: list[str],
) -> None:
    values = [row[column] for column in columns]
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT OR REPLACE INTO {table}({', '.join(columns)}) VALUES ({placeholders})"
    conn.execute(sql, values)


def bootstrap_preholder_context(
    *,
    source_db_path: str | Path,
    target_db_path: str | Path,
    current_ts: int | None = None,
    lookback_sec: int = DEFAULT_LOOKBACK_SEC,
) -> dict[str, int]:
    current_ts = int(current_ts or time.time())
    min_ts = max(0, int(current_ts) - int(lookback_sec))
    source_path = Path(source_db_path)
    target_path = Path(target_db_path)

    source = _connect(source_path)
    target = _connect(target_path)
    try:
        forward_columns = _table_columns(target, "forward_audits")
        snapshot_columns = _table_columns(target, "snapshots")
        seed_rows = source.execute(
            "SELECT * FROM forward_audits WHERE action=? AND trigger_ts BETWEEN ? AND ? ORDER BY trigger_ts ASC",
            (PRE_HOLDER_DETECTOR, int(min_ts), int(current_ts)),
        ).fetchall()

        copied_forward_audits = 0
        copied_snapshots = 0
        pair_windows: dict[str, int] = {}

        for row in seed_rows:
            exists = _row_exists(
                target,
                table="forward_audits",
                where_sql="action=? AND pool_address=? AND trigger_ts=?",
                params=(row["action"], row["pool_address"], row["trigger_ts"]),
            )
            _insert_or_replace_row(target, table="forward_audits", row=row, columns=forward_columns)
            if not exists:
                copied_forward_audits += 1
            pair = str(row["pool_address"] or "").strip().lower()
            if not pair:
                continue
            pair_windows[pair] = min(int(row["trigger_ts"] or current_ts), pair_windows.get(pair, current_ts))

        for pair, start_ts in pair_windows.items():
            snapshot_rows = source.execute(
                "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ts ASC",
                (pair, int(start_ts), int(current_ts)),
            ).fetchall()
            for row in snapshot_rows:
                exists = _row_exists(
                    target,
                    table="snapshots",
                    where_sql="pool_address=? AND ts=?",
                    params=(row["pool_address"], row["ts"]),
                )
                _insert_or_replace_row(target, table="snapshots", row=row, columns=snapshot_columns)
                if not exists:
                    copied_snapshots += 1

        target.commit()
        return {
            "copied_forward_audits": int(copied_forward_audits),
            "copied_snapshots": int(copied_snapshots),
            "copied_alerts": 0,
            "seed_row_count": int(len(seed_rows)),
            "pair_count": int(len(pair_windows)),
        }
    finally:
        source.close()
        target.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bootstrap recent PRE_HOLDER_GOLD_WATCH context into a target dexscreen db.")
    parser.add_argument("--source-db-path", required=True)
    parser.add_argument("--target-db-path", required=True)
    parser.add_argument("--current-ts", type=int, default=0)
    parser.add_argument("--lookback-sec", type=int, default=DEFAULT_LOOKBACK_SEC)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    summary = bootstrap_preholder_context(
        source_db_path=args.source_db_path,
        target_db_path=args.target_db_path,
        current_ts=int(args.current_ts or 0) or None,
        lookback_sec=int(args.lookback_sec),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
