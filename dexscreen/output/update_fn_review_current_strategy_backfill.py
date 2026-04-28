from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from dexscreen import live_monitor
from dexscreen.output import update_current_strategy_replay_audit as replay_audit


OUTPUT_ROOT = Path(__file__).resolve().parent
GOLD_HUNTER_ROOT = OUTPUT_ROOT / "gold_hunter"
DEFAULT_FN_REVIEW_PATH = GOLD_HUNTER_ROOT / "fn_review.jsonl"
DEFAULT_ACHIEVERS_SEEN_PATH = GOLD_HUNTER_ROOT / "achievers_seen.jsonl"
DEFAULT_CANDIDATES_PATH = GOLD_HUNTER_ROOT / "candidates_seen.jsonl"
DEFAULT_SOURCE_DB_PATH = OUTPUT_ROOT / "dexscreen.db"


def _read_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        handle.write(content)
        temp_path = Path(handle.name)
    temp_path.replace(path)


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_write_text(
        path,
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
    )


def _history_rows_for_fn(
    *,
    token_address: str,
    hit_ts: int,
    histories_by_token: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    if not token_address or hit_ts <= 0:
        return []
    rows = histories_by_token.get(token_address, [])
    if not rows:
        return []
    return [row for row in rows if replay_audit._safe_int(row.get("seen_ts")) <= hit_ts]


def _load_preloaded_histories(
    *,
    fn_rows: list[dict[str, Any]],
    candidates_path: Path,
) -> dict[str, list[dict[str, Any]]]:
    strict_records = [
        {
            "token_address": token_address,
            "hit_ts": hit_ts,
        }
        for row in fn_rows
        if (token_address := replay_audit._address(row.get("token_address")))
        and (hit_ts := replay_audit._safe_int(row.get("best_possible_alert_ts"))) > 0
    ]
    if not strict_records:
        return {}
    return replay_audit.load_candidate_histories(
        candidates_path=candidates_path,
        strict_records=strict_records,
    )


def _fn_row_miss_payload(fn_row: dict[str, Any]) -> dict[str, Any]:
    features = fn_row.get("features_then") if isinstance(fn_row.get("features_then"), dict) else {}
    token_address = str(fn_row.get("token_address") or "").lower()
    pair_address = str(fn_row.get("pair_address") or features.get("pair_address") or "").lower()
    first_snapshot_ts = replay_audit._safe_int(features.get("first_snapshot_ts") or fn_row.get("T_seen"))
    first_snapshot_utc = str(features.get("first_snapshot_utc") or replay_audit._utc_from_ts(first_snapshot_ts))
    first_snapshot_market_cap = replay_audit._safe_float(
        features.get("first_snapshot_market_cap_usd") or fn_row.get("MC_at_possible_alert")
    )
    first_100k_ts = replay_audit._safe_int(features.get("first_100k_ts") or first_snapshot_ts)
    first_100k_market_cap = replay_audit._safe_float(
        features.get("first_100k_market_cap_usd") or first_snapshot_market_cap
    )
    first_100pct_ts = replay_audit._safe_int(features.get("first_100pct_ts") or fn_row.get("best_possible_alert_ts"))
    first_100pct_market_cap = replay_audit._safe_float(
        features.get("first_100pct_market_cap_usd") or first_snapshot_market_cap
    )
    reference_market_cap = replay_audit._safe_float(
        features.get("reference_market_cap_usd") or fn_row.get("future_peak_mc") or fn_row.get("MC_at_possible_alert")
    )
    peak_market_cap = replay_audit._safe_float(features.get("peak_market_cap_usd") or fn_row.get("future_peak_mc"))
    return {
        "symbol": str(fn_row.get("symbol") or "?"),
        "token_address": token_address,
        "pair_address": pair_address,
        "debot_url": str(features.get("debot_url") or f"https://app.debot.ai/token/eth/{token_address}"),
        "status": str(fn_row.get("why_not_alerted") or features.get("status") or "miss_no_alert"),
        "current_market_cap_usd": peak_market_cap or reference_market_cap,
        "reference_market_cap_usd": reference_market_cap,
        "peak_market_cap_usd": peak_market_cap or reference_market_cap,
        "first_snapshot_ts": first_snapshot_ts,
        "first_snapshot_utc": first_snapshot_utc,
        "first_snapshot_market_cap_usd": first_snapshot_market_cap,
        "first_100k_ts": first_100k_ts,
        "first_100k_utc": str(features.get("first_100k_utc") or replay_audit._utc_from_ts(first_100k_ts)),
        "first_100k_market_cap_usd": first_100k_market_cap,
        "first_100pct_ts": first_100pct_ts,
        "first_100pct_utc": str(features.get("first_100pct_utc") or replay_audit._utc_from_ts(first_100pct_ts)),
        "first_100pct_market_cap_usd": first_100pct_market_cap,
    }


def _strategy_fix_for_annotation(*, current_strategy_status: str, actionable: bool) -> str:
    if current_strategy_status == "rescued":
        return "Historical raw recall miss is already rescued by the current strategy; do not widen ENTER gates from this case."
    if not actionable:
        return "Current strategy still misses this case but classifies it as unactionable; improve source timing/coverage instead of widening ENTER gates."
    return "Review missed_pre100_window features and decide whether an ENTER_100 expansion or WATCH-to-ENTER escalation is justified."


def annotate_fn_row_current_strategy(
    fn_row: dict[str, Any],
    *,
    candidates_path: Path,
    source_db_path: Path,
    preloaded_histories: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    token_address = replay_audit._address(fn_row.get("token_address"))
    hit_ts = replay_audit._safe_int(fn_row.get("best_possible_alert_ts"))
    annotated = dict(fn_row)
    if not token_address or hit_ts <= 0:
        annotated["current_strategy_status"] = "unknown_missing_token_or_ts"
        annotated["actionable"] = False
        annotated["root_cause"] = "missing_token_or_best_possible_alert_ts"
        annotated["strategy_fix"] = _strategy_fix_for_annotation(
            current_strategy_status="unknown_missing_token_or_ts",
            actionable=False,
        )
        return annotated

    histories = preloaded_histories
    if histories is None:
        histories = replay_audit.load_candidate_histories(
            candidates_path=candidates_path,
            strict_records=[{"token_address": token_address, "hit_ts": hit_ts}],
        )
    history_rows = _history_rows_for_fn(
        token_address=token_address,
        hit_ts=hit_ts,
        histories_by_token=histories,
    )
    if not history_rows:
        annotated["current_strategy_status"] = "unknown_no_candidate_history"
        annotated["actionable"] = False
        annotated["root_cause"] = "missing_candidate_history"
        annotated["strategy_fix"] = _strategy_fix_for_annotation(
            current_strategy_status="unknown_no_candidate_history",
            actionable=False,
        )
        return annotated

    entry = live_monitor._replay_live_gainer_recall_miss_counterfactual(
        _fn_row_miss_payload(fn_row),
        history_rows=history_rows,
        source_db_path=source_db_path,
        current_ts=hit_ts,
    )
    if entry.get("rescued"):
        annotated.update(
            {
                "current_strategy_status": "rescued",
                "actionable": False,
                "root_cause": "current_strategy_rescued",
                "bucket": entry.get("bucket") or "",
                "first_reason": entry.get("first_reason") or "",
                "rescue_alert_detector": entry.get("rescue_alert_detector") or "",
                "rescue_alert_market_cap_usd": entry.get("rescue_alert_market_cap_usd"),
                "strategy_fix": _strategy_fix_for_annotation(
                    current_strategy_status="rescued",
                    actionable=False,
                ),
            }
        )
        return annotated

    entry = live_monitor._classify_live_gainer_recall_still_open_entry(
        entry,
        source_db_path=source_db_path,
        current_ts=hit_ts,
    )
    annotated.update(
        {
            "current_strategy_status": "still_open",
            "actionable": bool(entry.get("actionable", True)),
            "root_cause": str(entry.get("root_cause") or ""),
            "bucket": entry.get("bucket") or "",
            "first_reason": entry.get("first_reason") or "",
            "strategy_fix": _strategy_fix_for_annotation(
                current_strategy_status="still_open",
                actionable=bool(entry.get("actionable", True)),
            ),
        }
    )
    return annotated


def backfill_current_strategy_status(
    *,
    fn_review_path: Path | str = DEFAULT_FN_REVIEW_PATH,
    achievers_seen_path: Path | str = DEFAULT_ACHIEVERS_SEEN_PATH,
    candidates_path: Path | str = DEFAULT_CANDIDATES_PATH,
    source_db_path: Path | str = DEFAULT_SOURCE_DB_PATH,
) -> dict[str, Any]:
    fn_path = Path(fn_review_path)
    achievers_path = Path(achievers_seen_path)
    candidates = Path(candidates_path)
    source_db = Path(source_db_path)

    with tempfile.TemporaryDirectory(prefix="fn-review-backfill-") as tmpdir:
        local_source_db = Path(tmpdir) / source_db.name
        shutil.copy2(source_db, local_source_db)

        fn_rows = _read_jsonl_rows(fn_path)
        preloaded_histories = _load_preloaded_histories(
            fn_rows=fn_rows,
            candidates_path=candidates,
        )
        annotated_rows = [
            annotate_fn_row_current_strategy(
                row,
                candidates_path=candidates,
                source_db_path=local_source_db,
                preloaded_histories=preloaded_histories,
            )
            for row in fn_rows
        ]
        _write_jsonl(fn_path, annotated_rows)

        fn_index = {
            (
                replay_audit._address(row.get("token_address")),
                replay_audit._safe_int(row.get("best_possible_alert_ts")),
            ): row
            for row in annotated_rows
        }
        achiever_rows = _read_jsonl_rows(achievers_path)
        achiever_updates = 0
        updated_achievers: list[dict[str, Any]] = []
        for row in achiever_rows:
            updated = dict(row)
            if str(updated.get("source") or "") == "live_gainer_recall_miss":
                key = (
                    replay_audit._address(updated.get("token_address")),
                    replay_audit._safe_int(updated.get("reference_ts")),
                )
                fn_row = fn_index.get(key)
                if fn_row is not None:
                    updated["current_strategy_status"] = fn_row.get("current_strategy_status")
                    updated["actionable"] = fn_row.get("actionable")
                    updated["root_cause"] = fn_row.get("root_cause")
                    achiever_updates += 1
            updated_achievers.append(updated)
        _write_jsonl(achievers_path, updated_achievers)

    updated_fn_count = sum(
        1
        for row in annotated_rows
        if row.get("current_strategy_status") not in (None, "", "raw_only", "unknown_missing_token_or_ts", "unknown_no_candidate_history")
    )
    return {
        "ok": True,
        "fn_rows_total": len(fn_rows),
        "fn_rows_updated": updated_fn_count,
        "achiever_rows_total": len(achiever_rows),
        "achiever_rows_updated": achiever_updates,
        "fn_review_path": str(fn_path),
        "achievers_seen_path": str(achievers_path),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Backfill fn_review and achievers_seen with current-strategy status.")
    parser.add_argument("--fn-review", default=str(DEFAULT_FN_REVIEW_PATH))
    parser.add_argument("--achievers-seen", default=str(DEFAULT_ACHIEVERS_SEEN_PATH))
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES_PATH))
    parser.add_argument("--db", default=str(DEFAULT_SOURCE_DB_PATH))
    args = parser.parse_args(argv)
    result = backfill_current_strategy_status(
        fn_review_path=Path(args.fn_review),
        achievers_seen_path=Path(args.achievers_seen),
        candidates_path=Path(args.candidates),
        source_db_path=Path(args.db),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
