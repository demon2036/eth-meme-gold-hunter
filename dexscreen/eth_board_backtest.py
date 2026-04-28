from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from dexscreen.eth_board_scanner import BoardRow, fetch_positive_board_rows
from dexscreen.eth_board_store import EthBoardStore
from dexscreen.market_api import MarketApiClient


DEFAULT_DB_PATH = Path("dexscreen/output/eth_board_backtest.db")
DEFAULT_SUMMARY_PATH = Path("dexscreen/output/eth_board_backtest_summary.json")
DEFAULT_SCAN_LATEST_PATH = Path("dexscreen/output/eth_board_scan_latest.json")
SUPPORTED_TIMEFRAMES = ("m5", "h1", "h6")
ENTER_HIGH_CONFIDENCE_GATE = {
    "market_cap_usd_min": 20_000.0,
    "market_cap_usd_max": 50_000.0,
    "max_price_change_pct_min": 200.0,
    "best_board_rank_max": 3,
}
ENTER_BALANCED_GATE = {
    "market_cap_usd_min": 20_000.0,
    "market_cap_usd_max": 100_000.0,
    "max_price_change_pct_min": 200.0,
    "best_board_rank_max": 15,
    "liquidity_usd_min": 10_000.0,
    "timeframe_count_min": 2,
}
RECALL_GUARD_FILTERED_GATE = {
    "market_cap_usd_min": 5_000.0,
    "max_price_change_pct_min": 4.5,
    "best_board_rank_max": 60,
}


def default_precision_strategy() -> dict[str, Any]:
    return {
        "max_market_cap_usd": 100_000.0,
        "min_liquidity_usd": 5_000.0,
        "min_m5_change_pct": 15.0,
        "min_h1_change_pct": 20.0,
        "min_positive_board_count": 2.0,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ETH DexScreener rolling board backtest")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--summary-path", type=Path, default=DEFAULT_SUMMARY_PATH)
    parser.add_argument("--scan-latest-path", type=Path, default=DEFAULT_SCAN_LATEST_PATH)
    parser.add_argument("--interval-sec", type=int, default=60)
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--recall-guard",
        action="store_true",
        help="Emit a fallback alert for every new ETH positive-board session that precision does not alert. Enabled by default unless --precision-only is set.",
    )
    parser.add_argument(
        "--recall-guard-filtered",
        action="store_true",
        help="Experimentally filter recall-guard alerts with the historical no-miss gate.",
    )
    parser.add_argument(
        "--precision-only",
        action="store_true",
        help="Disable the default no-omission recall guard and run only precision_v1 alerts.",
    )
    return parser


def strategy_from_args(args: argparse.Namespace) -> dict[str, Any]:
    strategy = default_precision_strategy()
    if not bool(args.precision_only) or bool(args.recall_guard) or bool(args.recall_guard_filtered):
        strategy["enable_recall_guard"] = True
    if args.recall_guard_filtered:
        strategy["recall_guard_filtered"] = True
    return strategy


def run_cycle(
    *,
    db_path: Path,
    summary_path: Path,
    scan_latest_path: Path,
    alert_strategy: dict[str, Any] | None = None,
    now_ts: int | None = None,
    api: MarketApiClient | None = None,
) -> dict[str, Any]:
    current_ts = int(now_ts or time.time())
    strategy = dict(alert_strategy or default_precision_strategy())
    store = EthBoardStore(db_path)
    api = api or MarketApiClient()

    board_rows, warnings = scan_all_positive_boards(scanned_at_ts=current_ts)
    persist_board_scan(store=store, scanned_at_ts=current_ts, board_rows=board_rows, warnings=warnings)
    refresh_sessions_from_board_rows(store=store, board_rows=board_rows)
    refresh_active_session_snapshots(store=store, tracked_at_ts=current_ts, board_rows=board_rows, api=api, warnings=warnings)
    emitted = emit_precision_alerts(store=store, current_ts=current_ts, board_rows=board_rows, strategy=strategy)
    if bool(strategy.get("enable_recall_guard")):
        emitted += emit_recall_guard_alerts(
            store=store,
            current_ts=current_ts,
            board_rows=board_rows,
            filtered=bool(strategy.get("recall_guard_filtered")),
        )
    refresh_all_alert_evaluations(store=store, current_ts=current_ts)
    refresh_all_session_gold_outcomes(store=store, current_ts=current_ts)
    finalize_due_sessions(store=store, current_ts=current_ts)

    latest_payload = build_latest_scan_payload(scanned_at_ts=current_ts, board_rows=board_rows, warnings=warnings)
    write_json(scan_latest_path, latest_payload)

    summary = build_summary(
        store=store,
        scanned_at_ts=current_ts,
        board_rows=board_rows,
        warnings=warnings,
        emitted_alerts=emitted,
    )
    store.set_runtime_state("last_cycle", summary)
    write_json(summary_path, summary)
    return summary


def scan_all_positive_boards(*, scanned_at_ts: int) -> tuple[list[BoardRow], list[str]]:
    rows: list[BoardRow] = []
    warnings: list[str] = []
    for timeframe in SUPPORTED_TIMEFRAMES:
        try:
            rows.extend(fetch_positive_board_rows(timeframe=timeframe, scanned_at_ts=scanned_at_ts))
        except Exception as exc:  # pragma: no cover - runtime guard
            warnings.append(f"{timeframe}: {exc}")
    return rows, warnings


def persist_board_scan(
    *,
    store: EthBoardStore,
    scanned_at_ts: int,
    board_rows: list[BoardRow],
    warnings: list[str],
) -> None:
    scan_run_id = store.create_scan_run(scanned_at_ts=scanned_at_ts, warnings=warnings)
    store.insert_board_rows(scan_run_id=scan_run_id, rows=[row.as_dict() for row in board_rows])


def refresh_sessions_from_board_rows(*, store: EthBoardStore, board_rows: list[BoardRow]) -> None:
    for row in board_rows:
        store.upsert_board_observation(
            token_address=row.token_address,
            pair_address=row.pair_address,
            timeframe=row.timeframe,
            observed_at_ts=row.scanned_at_ts,
            board_rank=row.board_rank,
            symbol=row.symbol,
            token_name=row.token_name,
            price_change_pct=row.price_change_pct,
            market_cap_usd=row.market_cap_usd,
            fdv_usd=row.fdv_usd,
            liquidity_usd=row.liquidity_usd,
            price_usd=row.price_usd,
            raw=row.raw_json,
        )


def refresh_active_session_snapshots(
    *,
    store: EthBoardStore,
    tracked_at_ts: int,
    board_rows: list[BoardRow],
    api: MarketApiClient,
    warnings: list[str],
) -> None:
    board_row_map = _current_cycle_board_row_map(board_rows)
    for session in store.list_active_sessions():
        current_row = board_row_map.get(str(session["token_address"]))
        if current_row is not None:
            store.insert_tracked_snapshot(
                session_id=int(session["session_id"]),
                token_address=current_row.token_address,
                pair_address=current_row.pair_address,
                tracked_at_ts=tracked_at_ts,
                source_kind="board_scan",
                market_cap_usd=current_row.market_cap_usd,
                fdv_usd=current_row.fdv_usd,
                liquidity_usd=current_row.liquidity_usd,
                price_usd=current_row.price_usd,
                volume_m5_usd=None,
                volume_h1_usd=None,
                price_change_m5_pct=current_row.price_change_pct if current_row.timeframe == "m5" else None,
                price_change_h1_pct=current_row.price_change_pct if current_row.timeframe == "h1" else None,
                raw=current_row.raw_json,
            )
            continue
        snapshot = None
        source_kind = "token_primary_pair"
        try:
            snapshot = api.fetch_primary_pair_for_token(chain="ethereum", token_address=str(session["token_address"]))
        except Exception as exc:  # pragma: no cover - runtime guard
            warnings.append(f"track_primary:{session['token_address']}: {exc}")
        if snapshot is None:
            source_kind = "board_pair_fallback"
            try:
                snapshot = api.fetch_dexscreener_pair(chain="ethereum", pool_address=str(session["latest_pair_address"]))
            except Exception as exc:  # pragma: no cover - runtime guard
                warnings.append(f"track_fallback:{session['token_address']}: {exc}")
        if snapshot is None:
            warnings.append(f"track_missing:{session['token_address']}")
            continue
        store.insert_tracked_snapshot(
            session_id=int(session["session_id"]),
            token_address=snapshot.token_address,
            pair_address=snapshot.pool_address,
            tracked_at_ts=tracked_at_ts,
            source_kind=source_kind,
            market_cap_usd=snapshot.market_cap_usd,
            fdv_usd=snapshot.fdv_usd,
            liquidity_usd=snapshot.liquidity_usd,
            price_usd=snapshot.price_usd,
            volume_m5_usd=snapshot.volume_m5_usd,
            volume_h1_usd=snapshot.volume_h1_usd,
            price_change_m5_pct=snapshot.price_change_m5_pct,
            price_change_h1_pct=snapshot.price_change_h1_pct,
            raw=snapshot.raw,
        )


def emit_precision_alerts(
    *,
    store: EthBoardStore,
    current_ts: int,
    board_rows: list[BoardRow],
    strategy: dict[str, Any],
) -> int:
    board_map = _current_cycle_board_map(board_rows)
    emitted = 0
    for session in store.list_active_sessions():
        token_address = str(session["token_address"])
        current_board = board_map.get(token_address)
        if not current_board:
            continue
        fresh_snapshot = _current_cycle_snapshot(store=store, session_id=int(session["session_id"]), tracked_at_ts=current_ts)
        if fresh_snapshot is None:
            continue
        if _session_has_alert_for_strategy(store=store, session_id=int(session["session_id"]), strategy_name="precision_v1"):
            continue
        if not _passes_precision_strategy(board_context=current_board, snapshot=fresh_snapshot, strategy=strategy):
            continue
        store.record_strategy_alert(
            session_id=int(session["session_id"]),
            strategy_name="precision_v1",
            token_address=token_address,
            pair_address=str(fresh_snapshot["pair_address"]),
            alert_emitted_at=current_ts,
            alert_market_cap_usd=float(fresh_snapshot["market_cap_usd"]),
            alert_price_usd=_optional_float(fresh_snapshot["price_usd"]),
            decision_context={
                "timeframes": sorted(current_board["timeframes"]),
                "m5_change_pct": current_board["m5_change_pct"],
                "h1_change_pct": current_board["h1_change_pct"],
                "max_change_pct": current_board["max_change_pct"],
                "best_board_rank": current_board["best_board_rank"],
                "market_cap_usd": fresh_snapshot["market_cap_usd"],
                "liquidity_usd": fresh_snapshot["liquidity_usd"],
                **_success_tier_decision(
                    board_context=current_board,
                    snapshot=fresh_snapshot,
                    default_tier="watch_precision_v1",
                ),
            },
        )
        emitted += 1
    return emitted


def emit_recall_guard_alerts(
    *,
    store: EthBoardStore,
    current_ts: int,
    board_rows: list[BoardRow],
    filtered: bool = False,
) -> int:
    board_map = _current_cycle_board_map(board_rows)
    emitted = 0
    for session in store.list_active_sessions():
        token_address = str(session["token_address"])
        current_board = board_map.get(token_address)
        if not current_board:
            continue
        if _session_has_any_alert(store=store, session_id=int(session["session_id"])):
            continue
        fresh_snapshot = _current_cycle_snapshot(store=store, session_id=int(session["session_id"]), tracked_at_ts=current_ts)
        if fresh_snapshot is None or fresh_snapshot["market_cap_usd"] is None:
            continue
        if filtered and not _passes_recall_guard_filtered_gate(board_context=current_board, snapshot=fresh_snapshot):
            continue
        store.record_strategy_alert(
            session_id=int(session["session_id"]),
            strategy_name="recall_guard_v1",
            token_address=token_address,
            pair_address=str(fresh_snapshot["pair_address"]),
            alert_emitted_at=current_ts,
            alert_market_cap_usd=float(fresh_snapshot["market_cap_usd"]),
            alert_price_usd=_optional_float(fresh_snapshot["price_usd"]),
            decision_context={
                "timeframes": sorted(current_board["timeframes"]),
                "m5_change_pct": current_board["m5_change_pct"],
                "h1_change_pct": current_board["h1_change_pct"],
                "max_change_pct": current_board["max_change_pct"],
                "best_board_rank": current_board["best_board_rank"],
                "market_cap_usd": fresh_snapshot["market_cap_usd"],
                "liquidity_usd": fresh_snapshot["liquidity_usd"],
                "reason": "recall_guard_positive_board_session",
                **_success_tier_decision(
                    board_context=current_board,
                    snapshot=fresh_snapshot,
                    default_tier="watch_recall_guard_v1",
                ),
            },
        )
        emitted += 1
    return emitted


def refresh_all_alert_evaluations(*, store: EthBoardStore, current_ts: int) -> None:
    rows = store.db.execute("SELECT alert_id FROM strategy_alerts ORDER BY alert_id ASC").fetchall()
    for row in rows:
        store.refresh_alert_evaluation(alert_id=int(row["alert_id"]), current_ts=current_ts)


def refresh_all_session_gold_outcomes(*, store: EthBoardStore, current_ts: int) -> None:
    for session in store.list_active_sessions():
        store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=current_ts)
        store.refresh_severe_miss(session_id=int(session["session_id"]))


def finalize_due_sessions(*, store: EthBoardStore, current_ts: int) -> None:
    for session in store.list_active_sessions():
        if store.session_should_finalize(session_id=int(session["session_id"]), current_ts=current_ts):
            store.finalize_session(session_id=int(session["session_id"]), finalized_at=current_ts)


def build_latest_scan_payload(*, scanned_at_ts: int, board_rows: list[BoardRow], warnings: list[str]) -> dict[str, Any]:
    return {
        "scanned_at_ts": int(scanned_at_ts),
        "rows_seen": len(board_rows),
        "warnings": list(warnings),
        "rows": [row.as_dict() for row in board_rows],
    }


def build_summary(
    *,
    store: EthBoardStore,
    scanned_at_ts: int,
    board_rows: list[BoardRow],
    warnings: list[str],
    emitted_alerts: int,
) -> dict[str, Any]:
    alert_rows = store.db.execute("SELECT * FROM strategy_alerts ORDER BY alert_id ASC").fetchall()
    evaluation_rows = store.db.execute("SELECT * FROM alert_evaluations ORDER BY alert_id ASC").fetchall()
    gold_rows = store.db.execute(
        "SELECT * FROM session_gold_outcomes WHERE qualifies_gold_dog=1 ORDER BY session_id ASC"
    ).fetchall()
    severe_rows = store.db.execute("SELECT * FROM severe_misses WHERE is_severe_miss=1 ORDER BY session_id ASC").fetchall()
    gold_sessions = len(gold_rows)
    severe_misses = len(severe_rows)
    timely_alerted_gold_sessions = max(0, gold_sessions - severe_misses)
    by_timeframe = {timeframe: 0 for timeframe in SUPPORTED_TIMEFRAMES}
    for row in board_rows:
        by_timeframe[row.timeframe] = int(by_timeframe.get(row.timeframe, 0)) + 1
    return {
        "scanned_at_ts": int(scanned_at_ts),
        "warnings": list(warnings),
        "scan": {
            "rows_seen": len(board_rows),
            "by_timeframe": by_timeframe,
        },
        "alerts": {
            "emitted": int(emitted_alerts),
            "total": len(alert_rows),
        },
        "outcomes": {
            "total": len(evaluation_rows),
            "hit_alerts": sum(1 for row in evaluation_rows if int(row["is_hit"] or 0) == 1),
            "pending_alerts": sum(1 for row in evaluation_rows if str(row["outcome_status"]).startswith("pending")),
        },
        "severe_misses": {
            "count": severe_misses,
        },
        "gold_recall": {
            "gold_sessions": gold_sessions,
            "timely_alerted_gold_sessions": timely_alerted_gold_sessions,
            "severe_misses": severe_misses,
            "recall_pct": round((timely_alerted_gold_sessions / gold_sessions) * 100.0, 2) if gold_sessions > 0 else 0.0,
        },
        "action_outcomes": build_action_outcomes_summary(store),
        "success_optimization": build_success_optimization_summary(store),
    }


def build_action_outcomes_summary(store: EthBoardStore) -> dict[str, Any]:
    rows = store.db.execute(
        """
        SELECT
            a.decision_context_json,
            COALESCE(e.is_hit, 0) AS is_hit,
            COALESCE(e.outcome_status, '') AS outcome_status
        FROM strategy_alerts a
        LEFT JOIN alert_evaluations e USING(alert_id)
        ORDER BY a.alert_id ASC
        """
    ).fetchall()
    by_action: dict[str, dict[str, Any]] = {}
    by_success_tier: dict[str, dict[str, Any]] = {}
    for row in rows:
        context = json.loads(row["decision_context_json"] or "{}")
        _add_outcome_bucket(
            by_action,
            key=str(context.get("alert_action") or "UNKNOWN"),
            is_hit=bool(row["is_hit"]),
            outcome_status=str(row["outcome_status"] or ""),
        )
        _add_outcome_bucket(
            by_success_tier,
            key=str(context.get("success_tier") or "unknown"),
            is_hit=bool(row["is_hit"]),
            outcome_status=str(row["outcome_status"] or ""),
        )
    return {"by_action": by_action, "by_success_tier": by_success_tier}


def _add_outcome_bucket(
    buckets: dict[str, dict[str, Any]],
    *,
    key: str,
    is_hit: bool,
    outcome_status: str,
) -> None:
    bucket = buckets.setdefault(
        key,
        {
            "total_alerts": 0,
            "hit_alerts": 0,
            "miss_alerts": 0,
            "pending_alerts": 0,
            "hit_rate_pct": 0.0,
        },
    )
    bucket["total_alerts"] += 1
    if is_hit:
        bucket["hit_alerts"] += 1
    elif outcome_status.startswith("pending"):
        bucket["pending_alerts"] += 1
    else:
        bucket["miss_alerts"] += 1
    completed = bucket["hit_alerts"] + bucket["miss_alerts"]
    bucket["hit_rate_pct"] = round((bucket["hit_alerts"] / completed) * 100.0, 2) if completed else 0.0


def build_success_optimization_summary(store: EthBoardStore) -> dict[str, Any]:
    rows = _first_seen_feature_rows(store)
    return {
        "enter_high_confidence_v1": _success_tier_stats(
            rows,
            gate=ENTER_HIGH_CONFIDENCE_GATE,
            predicate=lambda row: (
                float(row["market_cap_usd"]) >= ENTER_HIGH_CONFIDENCE_GATE["market_cap_usd_min"]
                and float(row["market_cap_usd"]) <= ENTER_HIGH_CONFIDENCE_GATE["market_cap_usd_max"]
                and float(row["max_price_change_pct"]) >= ENTER_HIGH_CONFIDENCE_GATE["max_price_change_pct_min"]
                and int(row["best_board_rank"]) <= ENTER_HIGH_CONFIDENCE_GATE["best_board_rank_max"]
            ),
        ),
        "enter_balanced_v1": _success_tier_stats(
            rows,
            gate=ENTER_BALANCED_GATE,
            predicate=lambda row: (
                float(row["market_cap_usd"]) >= ENTER_BALANCED_GATE["market_cap_usd_min"]
                and float(row["market_cap_usd"]) <= ENTER_BALANCED_GATE["market_cap_usd_max"]
                and float(row["max_price_change_pct"]) >= ENTER_BALANCED_GATE["max_price_change_pct_min"]
                and int(row["best_board_rank"]) <= ENTER_BALANCED_GATE["best_board_rank_max"]
                and float(row["liquidity_usd"]) >= ENTER_BALANCED_GATE["liquidity_usd_min"]
                and int(row["timeframe_count"]) >= ENTER_BALANCED_GATE["timeframe_count_min"]
            ),
        ),
        "recall_guard_filtered_v1": _success_tier_stats(
            rows,
            gate=RECALL_GUARD_FILTERED_GATE,
            predicate=lambda row: (
                float(row["market_cap_usd"]) >= RECALL_GUARD_FILTERED_GATE["market_cap_usd_min"]
                and float(row["max_price_change_pct"]) >= RECALL_GUARD_FILTERED_GATE["max_price_change_pct_min"]
                and int(row["best_board_rank"]) <= RECALL_GUARD_FILTERED_GATE["best_board_rank_max"]
            ),
        ),
    }


def _first_seen_feature_rows(store: EthBoardStore) -> list[dict[str, Any]]:
    rows = store.db.execute(
        """
        WITH first_rows AS (
            SELECT
                s.session_id,
                MAX(b.price_change_pct) AS max_price_change_pct,
                MIN(b.board_rank) AS best_board_rank,
                COUNT(DISTINCT b.timeframe) AS timeframe_count,
                MAX(COALESCE(b.market_cap_usd, b.fdv_usd, 0)) AS board_market_cap_usd,
                MAX(COALESCE(b.liquidity_usd, 0)) AS liquidity_usd
            FROM tracked_sessions s
            LEFT JOIN board_scan_runs r ON r.scanned_at_ts=s.first_seen_at
            LEFT JOIN board_scan_rows b ON b.token_address=s.token_address AND b.scan_run_id=r.scan_run_id
            GROUP BY s.session_id
        )
        SELECT
            s.session_id,
            COALESCE(o.qualifies_gold_dog, 0) AS is_gold,
            COALESCE(s.first_seen_market_cap_usd, first_rows.board_market_cap_usd, 0) AS market_cap_usd,
            COALESCE(first_rows.max_price_change_pct, 0) AS max_price_change_pct,
            COALESCE(first_rows.best_board_rank, 999999) AS best_board_rank,
            COALESCE(first_rows.timeframe_count, 0) AS timeframe_count,
            COALESCE(first_rows.liquidity_usd, 0) AS liquidity_usd
        FROM tracked_sessions s
        LEFT JOIN first_rows USING(session_id)
        LEFT JOIN session_gold_outcomes o USING(session_id)
        ORDER BY s.session_id ASC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def _success_tier_stats(rows: list[dict[str, Any]], *, gate: dict[str, Any], predicate: Any) -> dict[str, Any]:
    selected = [row for row in rows if predicate(row)]
    total_gold = sum(1 for row in rows if int(row.get("is_gold") or 0) == 1)
    selected_gold = sum(1 for row in selected if int(row.get("is_gold") or 0) == 1)
    selected_count = len(selected)
    return {
        "gate": dict(gate),
        "selected_sessions": selected_count,
        "gold_sessions": selected_gold,
        "non_gold_sessions": selected_count - selected_gold,
        "precision_pct": round((selected_gold / selected_count) * 100.0, 2) if selected_count > 0 else 0.0,
        "gold_recall_pct": round((selected_gold / total_gold) * 100.0, 2) if total_gold > 0 else 0.0,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    args = build_parser().parse_args()
    strategy = strategy_from_args(args)
    if args.once:
        run_cycle(
            db_path=args.db_path,
            summary_path=args.summary_path,
            scan_latest_path=args.scan_latest_path,
            alert_strategy=strategy,
        )
        return
    while True:  # pragma: no cover - runtime loop
        started = time.time()
        run_cycle(
            db_path=args.db_path,
            summary_path=args.summary_path,
            scan_latest_path=args.scan_latest_path,
            alert_strategy=strategy,
        )
        elapsed = time.time() - started
        time.sleep(max(0.0, float(args.interval_sec) - elapsed))


def _current_cycle_board_map(board_rows: list[BoardRow]) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    for row in board_rows:
        item = mapping.setdefault(
            row.token_address,
            {
                "timeframes": set(),
                "m5_change_pct": 0.0,
                "h1_change_pct": 0.0,
                "max_change_pct": 0.0,
                "best_board_rank": row.board_rank,
            },
        )
        item["timeframes"].add(row.timeframe)
        item["max_change_pct"] = max(float(item["max_change_pct"]), float(row.price_change_pct))
        item["best_board_rank"] = min(int(item["best_board_rank"]), int(row.board_rank))
        if row.timeframe == "m5":
            item["m5_change_pct"] = max(float(item["m5_change_pct"]), float(row.price_change_pct))
        if row.timeframe == "h1":
            item["h1_change_pct"] = max(float(item["h1_change_pct"]), float(row.price_change_pct))
    return mapping


def _current_cycle_board_row_map(board_rows: list[BoardRow]) -> dict[str, BoardRow]:
    mapping: dict[str, BoardRow] = {}
    for row in board_rows:
        current = mapping.get(row.token_address)
        if current is None:
            mapping[row.token_address] = row
            continue
        current_liq = float(current.liquidity_usd or 0.0)
        row_liq = float(row.liquidity_usd or 0.0)
        current_mc = float(current.market_cap_usd or 0.0)
        row_mc = float(row.market_cap_usd or 0.0)
        if (row_liq, row_mc, -row.board_rank) > (current_liq, current_mc, -current.board_rank):
            mapping[row.token_address] = row
    return mapping


def _current_cycle_snapshot(*, store: EthBoardStore, session_id: int, tracked_at_ts: int) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT * FROM tracked_snapshots WHERE session_id=? AND tracked_at_ts=? ORDER BY snapshot_id DESC LIMIT 1",
        (int(session_id), int(tracked_at_ts)),
    ).fetchone()
    return dict(row) if row else None


def _session_has_alert_for_strategy(*, store: EthBoardStore, session_id: int, strategy_name: str) -> bool:
    row = store.db.execute(
        "SELECT 1 FROM strategy_alerts WHERE session_id=? AND strategy_name=? LIMIT 1",
        (int(session_id), str(strategy_name)),
    ).fetchone()
    return row is not None


def _session_has_any_alert(*, store: EthBoardStore, session_id: int) -> bool:
    row = store.db.execute(
        "SELECT 1 FROM strategy_alerts WHERE session_id=? LIMIT 1",
        (int(session_id),),
    ).fetchone()
    return row is not None


def _passes_precision_strategy(
    *,
    board_context: dict[str, Any],
    snapshot: dict[str, Any],
    strategy: dict[str, Any],
) -> bool:
    market_cap_usd = _optional_float(snapshot.get("market_cap_usd"))
    liquidity_usd = _optional_float(snapshot.get("liquidity_usd"))
    if market_cap_usd is None or liquidity_usd is None:
        return False
    if market_cap_usd > float(strategy["max_market_cap_usd"]):
        return False
    if liquidity_usd < float(strategy["min_liquidity_usd"]):
        return False
    if float(board_context.get("m5_change_pct") or 0.0) >= float(strategy["min_m5_change_pct"]):
        return True
    if float(board_context.get("h1_change_pct") or 0.0) >= float(strategy["min_h1_change_pct"]):
        return True
    return len(board_context.get("timeframes") or set()) >= int(strategy["min_positive_board_count"])


def _success_tier_decision(
    *,
    board_context: dict[str, Any],
    snapshot: dict[str, Any],
    default_tier: str,
) -> dict[str, Any]:
    if _passes_enter_high_confidence_gate(board_context=board_context, snapshot=snapshot):
        return {
            "success_tier": "enter_high_confidence_v1",
            "alert_action": "ENTER",
            "success_tier_gate": dict(ENTER_HIGH_CONFIDENCE_GATE),
        }
    if _passes_enter_balanced_gate(board_context=board_context, snapshot=snapshot):
        return {
            "success_tier": "enter_balanced_v1",
            "alert_action": "ENTER",
            "success_tier_gate": dict(ENTER_BALANCED_GATE),
        }
    return {
        "success_tier": str(default_tier),
        "alert_action": "WATCH",
        "success_tier_gate": {},
    }


def _passes_enter_high_confidence_gate(*, board_context: dict[str, Any], snapshot: dict[str, Any]) -> bool:
    market_cap_usd = _optional_float(snapshot.get("market_cap_usd"))
    if market_cap_usd is None:
        return False
    return (
        market_cap_usd >= float(ENTER_HIGH_CONFIDENCE_GATE["market_cap_usd_min"])
        and market_cap_usd <= float(ENTER_HIGH_CONFIDENCE_GATE["market_cap_usd_max"])
        and float(board_context.get("max_change_pct") or 0.0) >= float(ENTER_HIGH_CONFIDENCE_GATE["max_price_change_pct_min"])
        and int(board_context.get("best_board_rank") or 999999) <= int(ENTER_HIGH_CONFIDENCE_GATE["best_board_rank_max"])
    )


def _passes_enter_balanced_gate(*, board_context: dict[str, Any], snapshot: dict[str, Any]) -> bool:
    market_cap_usd = _optional_float(snapshot.get("market_cap_usd"))
    liquidity_usd = _optional_float(snapshot.get("liquidity_usd"))
    if market_cap_usd is None or liquidity_usd is None:
        return False
    return (
        market_cap_usd >= float(ENTER_BALANCED_GATE["market_cap_usd_min"])
        and market_cap_usd <= float(ENTER_BALANCED_GATE["market_cap_usd_max"])
        and float(board_context.get("max_change_pct") or 0.0) >= float(ENTER_BALANCED_GATE["max_price_change_pct_min"])
        and int(board_context.get("best_board_rank") or 999999) <= int(ENTER_BALANCED_GATE["best_board_rank_max"])
        and liquidity_usd >= float(ENTER_BALANCED_GATE["liquidity_usd_min"])
        and len(board_context.get("timeframes") or set()) >= int(ENTER_BALANCED_GATE["timeframe_count_min"])
    )


def _passes_recall_guard_filtered_gate(*, board_context: dict[str, Any], snapshot: dict[str, Any]) -> bool:
    market_cap_usd = _optional_float(snapshot.get("market_cap_usd"))
    if market_cap_usd is None:
        return False
    return (
        market_cap_usd >= float(RECALL_GUARD_FILTERED_GATE["market_cap_usd_min"])
        and float(board_context.get("max_change_pct") or 0.0) >= float(RECALL_GUARD_FILTERED_GATE["max_price_change_pct_min"])
        and int(board_context.get("best_board_rank") or 999999) <= int(RECALL_GUARD_FILTERED_GATE["best_board_rank_max"])
    )


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


if __name__ == "__main__":
    main()
