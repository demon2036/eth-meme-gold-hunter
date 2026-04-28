from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from itertools import combinations, product
from pathlib import Path
from typing import Any

from dexscreen.live_monitor import (
    precision_capture_ignition_gate_settings,
    precision_ignition_gate_settings,
    row_passes_precision_capture_ignition_gate,
    row_passes_fast_mover_gate,
    row_passes_precision_ignition_gate,
)
from dexscreen.store import DexscreenStore


DEFAULT_REPORT_RUN_ROOT = Path("data/promo_report_runs")
DEFAULT_DB_PATH = Path("dexscreen/output/dexscreen.db")
DEFAULT_OUTPUT_PATH = Path("dexscreen/output/report_run_backtest.json")
ENTER_100_MIN_COMPLETED = 5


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


def _parse_trigger_ts(row: dict[str, Any], run_dir: Path) -> int:
    raw_ms = row.get("latest_event_ts_ms")
    if raw_ms not in (None, ""):
        return max(1, _safe_int(raw_ms) // 1000)
    latest_event_time = str(row.get("latest_event_time") or "").strip()
    if latest_event_time:
        try:
            return int(datetime.fromisoformat(latest_event_time.replace("Z", "+00:00")).timestamp())
        except ValueError:
            pass
    try:
        return int(run_dir.name.split("-", 1)[0])
    except (ValueError, IndexError):
        return int(time.time())


def _load_pair_payload(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "dex_pair_current.json"
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    if isinstance(pairs, list) and pairs:
        return pairs[0] if isinstance(pairs[0], dict) else {}
    if isinstance(payload, dict) and isinstance(payload.get("pair"), dict):
        return payload["pair"]
    return {}


def _fill_from_pair_payload(candidate: dict[str, Any], pair_payload: dict[str, Any]) -> dict[str, Any]:
    filled = dict(candidate)
    price_change = pair_payload.get("priceChange") if isinstance(pair_payload.get("priceChange"), dict) else {}
    txns = pair_payload.get("txns") if isinstance(pair_payload.get("txns"), dict) else {}
    m5_txns = txns.get("m5") if isinstance(txns.get("m5"), dict) else {}
    liquidity = pair_payload.get("liquidity") if isinstance(pair_payload.get("liquidity"), dict) else {}
    if not filled.get("m5_change_pct"):
        filled["m5_change_pct"] = _safe_float(price_change.get("m5"))
    if not filled.get("m5_buys"):
        filled["m5_buys"] = _safe_int(m5_txns.get("buys"))
    if not filled.get("m5_sells"):
        filled["m5_sells"] = _safe_int(m5_txns.get("sells"))
    if not filled.get("liquidity_usd"):
        filled["liquidity_usd"] = _safe_float(liquidity.get("usd"))
    if not filled.get("market_cap_usd"):
        filled["market_cap_usd"] = _safe_float(pair_payload.get("marketCap") or pair_payload.get("fdv"))
    return filled


def _passes_ignition_gate(candidate: dict[str, Any]) -> bool:
    return (
        _safe_float(candidate.get("liquidity_usd")) >= 5_000.0
        and _safe_float(candidate.get("m5_change_pct")) > 15.0
        and _safe_float(candidate.get("market_cap_usd")) >= 10_000.0
        and _safe_int(candidate.get("m5_buys")) >= 2
    )


def _infer_gate_source(row: dict[str, Any], candidate: dict[str, Any]) -> str:
    initial_gate = str(row.get("initial_report_gate_source") or "").strip()
    if initial_gate:
        return initial_gate
    gate_source = str(row.get("report_gate_source") or "").strip()
    if gate_source:
        return gate_source

    source_rows = row.get("source_rows") if isinstance(row.get("source_rows"), dict) else {}
    source_tags = set(str(tag or "").strip() for tag in (row.get("source_tags") or []))
    has_ignition_context = "ignition" in source_rows or "ignition" in source_tags
    has_mover_context = "movers" in source_rows or "movers" in source_tags or "mover" in source_tags
    if has_ignition_context and _passes_ignition_gate(candidate):
        return "dex_ignition"
    if has_mover_context and row_passes_fast_mover_gate(candidate):
        return "dex_mover_1m"
    return ""


def _candidate_event_key(candidate: dict[str, Any]) -> tuple[str, str, int]:
    return (
        str(candidate.get("gate_source") or "").strip(),
        str(candidate.get("pair_address") or "").strip().lower(),
        int(candidate.get("trigger_ts") or 0),
    )


def _candidate_quality_score(candidate: dict[str, Any]) -> tuple[Any, ...]:
    return (
        _safe_float(candidate.get("m5_change_pct")),
        _safe_float(candidate.get("one_minute_diff_pct")),
        _safe_int(candidate.get("m5_buys")),
        _safe_int(candidate.get("kols")),
        _safe_float(candidate.get("liquidity_usd")),
        _safe_float(candidate.get("market_cap_usd")),
        len(candidate.get("source_tags") or []),
        str(candidate.get("latest_event_time") or ""),
        str(candidate.get("run_id") or ""),
    )


def load_report_run_candidate(run_dir: str | Path) -> dict[str, Any] | None:
    run_dir = Path(run_dir)
    context_path = run_dir / "context.json"
    if not context_path.exists():
        return None
    try:
        payload = json.loads(context_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None
    row = payload.get("row")
    if not isinstance(row, dict):
        return None

    candidate = {
        "run_id": run_dir.name,
        "run_dir": str(run_dir),
        "token_address": str(row.get("token_address") or "").strip().lower(),
        "pair_address": str(row.get("pair_address") or "").strip().lower(),
        "symbol": str(row.get("symbol") or "").strip(),
        "name": str(row.get("name") or row.get("symbol") or "").strip(),
        "trigger_ts": _parse_trigger_ts(row, run_dir),
        "market_cap_usd": _safe_float(row.get("initial_market_cap_usd") or row.get("market_cap_usd")),
        "liquidity_usd": _safe_float(row.get("initial_liquidity_usd") or row.get("liquidity_usd")),
        "m5_change_pct": _safe_float(row.get("initial_m5_change_pct") or row.get("m5_change_pct")),
        "m5_buys": _safe_int(row.get("initial_m5_buys") or row.get("m5_buys")),
        "m5_sells": _safe_int(row.get("m5_sells")),
        "one_minute_diff_pct": _safe_float(row.get("one_minute_diff_pct")),
        "kols": _safe_int(row.get("kols")),
        "kol_hold_count": _safe_int(row.get("kol_hold_count")),
        "smart_wallet_count": _safe_int(row.get("smart_wallet_count")),
        "source_tags": list(row.get("source_tags") or []),
        "latest_event_time": str(row.get("latest_event_time") or ""),
        "initial_capture_time": str(row.get("initial_capture_time") or ""),
    }
    candidate = _fill_from_pair_payload(candidate, _load_pair_payload(run_dir))
    candidate["gate_source"] = _infer_gate_source(row, candidate)
    candidate["report_eligible"] = bool(candidate["gate_source"])
    return candidate if candidate["token_address"] and candidate["pair_address"] else None


def iter_report_run_candidates(report_run_root: str | Path) -> list[dict[str, Any]]:
    root = Path(report_run_root)
    if not root.exists():
        return []
    deduped: dict[tuple[str, str, int], dict[str, Any]] = {}
    for run_dir in sorted([p for p in root.iterdir() if p.is_dir()]):
        candidate = load_report_run_candidate(run_dir)
        if candidate and candidate.get("report_eligible"):
            key = _candidate_event_key(candidate)
            current = deduped.get(key)
            if current is None or _candidate_quality_score(candidate) > _candidate_quality_score(current):
                deduped[key] = candidate
    return list(deduped.values())


def _snapshot_max_ts(store: DexscreenStore) -> int:
    row = store.db.execute("SELECT MAX(ts) AS max_ts FROM snapshots").fetchone()
    return int(row["max_ts"] or 0) if row else 0


def _load_candidate_outcomes(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for candidate in candidates:
        outcome = store.refresh_alert_outcome(
            detector=str(candidate.get("gate_source") or ""),
            pool_address=str(candidate.get("pair_address") or ""),
            trigger_ts=int(candidate.get("trigger_ts") or 0),
            current_ts=int(current_ts),
        )
        rows.append(
            {
                **candidate,
                "outcome_status": str((outcome or {}).get("status") or "pending_1h"),
                "success": bool((outcome or {}).get("success")),
            }
        )
    return rows


def _summarize_candidate_outcomes(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    pending = 0
    completed = 0
    hits = 0
    for row in rows:
        status = str(row.get("outcome_status") or "pending_1h")
        if status == "pending_1h":
            pending += 1
            continue
        completed += 1
        if bool(row.get("success")):
            hits += 1
    misses = completed - hits
    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "hits": hits,
        "misses": misses,
        "hit_rate_pct": round((hits / completed) * 100.0, 2) if completed > 0 else 0.0,
    }


def _precision_completed_windows(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    completed = sorted(
        [row for row in rows if row.get("outcome_status") != "pending_1h"],
        key=lambda row: int(row.get("trigger_ts") or 0),
    )
    midpoint = len(completed) // 2
    return {
        "older_half": completed[:midpoint],
        "newer_half": completed[midpoint:],
        "recent_20": completed[-20:],
    }


def _window_stats(
    rows: list[dict[str, Any]],
    added_rows: list[dict[str, Any]],
    *,
    windows: dict[str, list[dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    row_keys = {(str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) for row in rows}
    added_keys = {(str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) for row in added_rows}
    stats: dict[str, dict[str, Any]] = {}
    for name, window_rows in windows.items():
        window_keys = {(str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) for row in window_rows}
        window_subset = [row for row in window_rows if (str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) in row_keys]
        window_added = [row for row in window_rows if (str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) in added_keys]
        stats[name] = {
            **_summarize_candidate_outcomes(window_subset),
            **{f"added_{k}": v for k, v in _summarize_candidate_outcomes(window_added).items()},
        }
    return stats


def _window_outcome_stats(
    rows: list[dict[str, Any]],
    *,
    windows: dict[str, list[dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    row_keys = {(str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) for row in rows}
    stats: dict[str, dict[str, Any]] = {}
    for name, window_rows in windows.items():
        window_subset = [
            row
            for row in window_rows
            if (str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) in row_keys
        ]
        stats[name] = _summarize_candidate_outcomes(window_subset)
    return stats


def build_ignition_gate_comparison(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
) -> dict[str, Any]:
    legacy_rows = [row for row in candidates if row.get("gate_source") == "dex_ignition"]
    precision_rows = [row for row in legacy_rows if row_passes_precision_ignition_gate(row)]
    legacy = _summarize_candidate_outcomes(_load_candidate_outcomes(legacy_rows, store=store, current_ts=current_ts))
    precision = _summarize_candidate_outcomes(_load_candidate_outcomes(precision_rows, store=store, current_ts=current_ts))
    legacy_total = int(legacy.get("total") or 0)
    legacy_completed = int(legacy.get("completed") or 0)
    legacy_hit_rate = float(legacy.get("hit_rate_pct") or 0.0)
    precision_hit_rate = float(precision.get("hit_rate_pct") or 0.0)
    return {
        "legacy": {"gate": "dex_ignition", **legacy},
        "precision": {"gate": "dex_ignition_precision", **precision},
        "precision_vs_legacy": {
            "candidate_reduction": legacy_total - int(precision.get("total") or 0),
            "candidate_reduction_pct": round(((legacy_total - int(precision.get("total") or 0)) / legacy_total) * 100.0, 2) if legacy_total > 0 else 0.0,
            "completed_reduction": legacy_completed - int(precision.get("completed") or 0),
            "completed_reduction_pct": round(((legacy_completed - int(precision.get("completed") or 0)) / legacy_completed) * 100.0, 2) if legacy_completed > 0 else 0.0,
            "hit_rate_pct_delta": round(precision_hit_rate - legacy_hit_rate, 2),
        },
    }


def build_precision_capture_gate_comparison(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
) -> dict[str, Any]:
    legacy_rows = [row for row in candidates if row.get("gate_source") == "dex_ignition"]
    precision_rows = [row for row in legacy_rows if row_passes_precision_ignition_gate(row)]
    capture_rows = [row for row in legacy_rows if row_passes_precision_capture_ignition_gate(row)]
    precision_outcomes = _load_candidate_outcomes(precision_rows, store=store, current_ts=current_ts)
    capture_outcomes = _load_candidate_outcomes(capture_rows, store=store, current_ts=current_ts)
    combined_outcomes = precision_outcomes + capture_outcomes
    precision = _summarize_candidate_outcomes(precision_outcomes)
    capture = _summarize_candidate_outcomes(capture_outcomes)
    combined = _summarize_candidate_outcomes(combined_outcomes)
    added_completed = int(combined.get("completed") or 0) - int(precision.get("completed") or 0)
    added_hits = int(combined.get("hits") or 0) - int(precision.get("hits") or 0)
    added_misses = int(combined.get("misses") or 0) - int(precision.get("misses") or 0)
    return {
        "capture": {"gate": "dex_ignition_precision_capture", **capture},
        "precision_plus_capture": {"gate": "dex_ignition_precision_plus_capture", **combined},
        "capture_vs_precision": {
            "added_total": int(combined.get("total") or 0) - int(precision.get("total") or 0),
            "added_completed": added_completed,
            "added_hits": added_hits,
            "added_misses": added_misses,
            "added_hit_rate_pct": round((added_hits / added_completed) * 100.0, 2) if added_completed > 0 else 0.0,
            "combined_hit_rate_pct_delta": round(
                float(combined.get("hit_rate_pct") or 0.0) - float(precision.get("hit_rate_pct") or 0.0),
                2,
            ),
        },
    }


def build_runtime_success_coverage_audit(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
) -> dict[str, Any]:
    outcomes = _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
    ignition_successes = [
        row
        for row in outcomes
        if row.get("gate_source") == "dex_ignition"
        and row.get("outcome_status") != "pending_1h"
        and bool(row.get("success"))
    ]
    precision_successes = [row for row in ignition_successes if row_passes_precision_ignition_gate(row)]
    capture_successes = [
        row for row in ignition_successes if not row_passes_precision_ignition_gate(row) and row_passes_precision_capture_ignition_gate(row)
    ]
    fast_mover_successes = [
        row
        for row in ignition_successes
        if not row_passes_precision_ignition_gate(row)
        and not row_passes_precision_capture_ignition_gate(row)
        and row_passes_fast_mover_gate(row)
    ]
    uncovered_successes = [
        row
        for row in ignition_successes
        if not row_passes_precision_ignition_gate(row)
        and not row_passes_precision_capture_ignition_gate(row)
        and not row_passes_fast_mover_gate(row)
    ]
    uncovered_top = sorted(
        uncovered_successes,
        key=lambda row: (
            _safe_float(row.get("market_cap_usd")),
            _safe_float(row.get("m5_change_pct")),
            _safe_int(row.get("m5_buys")),
        ),
        reverse=True,
    )[:10]
    covered_successes = len(precision_successes) + len(capture_successes) + len(fast_mover_successes)
    total_successes = len(ignition_successes)
    return {
        "total_ignition_successes": total_successes,
        "precision_successes": len(precision_successes),
        "capture_successes": len(capture_successes),
        "fast_mover_successes": len(fast_mover_successes),
        "covered_successes": covered_successes,
        "uncovered_successes": len(uncovered_successes),
        "cover_rate_pct": round((covered_successes / total_successes) * 100.0, 2) if total_successes > 0 else 0.0,
        "uncovered_top": [
            {
                "symbol": row.get("symbol"),
                "pair": row.get("pair_address"),
                "market_cap_usd": _safe_float(row.get("market_cap_usd")),
                "liquidity_usd": _safe_float(row.get("liquidity_usd")),
                "m5_change_pct": _safe_float(row.get("m5_change_pct")),
                "one_minute_diff_pct": _safe_float(row.get("one_minute_diff_pct")),
                "m5_buys": _safe_int(row.get("m5_buys")),
                "kols": _safe_int(row.get("kols")),
                "source_tags": list(row.get("source_tags") or []),
            }
            for row in uncovered_top
        ],
    }


def _runtime_uncovered_shadow_feature_catalog() -> list[dict[str, Any]]:
    return [
        {"key": "mc_le_15k", "label": "MC<=15k", "predicate": lambda row: _safe_float(row.get("market_cap_usd")) <= 15_000},
        {"key": "mc_le_20k", "label": "MC<=20k", "predicate": lambda row: _safe_float(row.get("market_cap_usd")) <= 20_000},
        {"key": "mc_ge_50k", "label": "MC>=50k", "predicate": lambda row: _safe_float(row.get("market_cap_usd")) >= 50_000},
        {"key": "liq_lt_7k", "label": "liq<7k", "predicate": lambda row: _safe_float(row.get("liquidity_usd")) < 7_000},
        {"key": "liq_ge_10k", "label": "liq>=10k", "predicate": lambda row: _safe_float(row.get("liquidity_usd")) >= 10_000},
        {"key": "m5_30_60", "label": "30<=m5<60", "predicate": lambda row: 30 <= _safe_float(row.get("m5_change_pct")) < 60},
        {"key": "m5_ge_60", "label": "m5>=60", "predicate": lambda row: _safe_float(row.get("m5_change_pct")) >= 60},
        {"key": "buys_ge_4", "label": "buys>=4", "predicate": lambda row: _safe_int(row.get("m5_buys")) >= 4},
        {"key": "buys_ge_8", "label": "buys>=8", "predicate": lambda row: _safe_int(row.get("m5_buys")) >= 8},
        {"key": "kols_ge_6", "label": "KOL>=6", "predicate": lambda row: _safe_int(row.get("kols")) >= 6},
        {"key": "one_eq_0", "label": "1m=0", "predicate": lambda row: _safe_float(row.get("one_minute_diff_pct")) == 0.0},
        {"key": "movers", "label": "has movers", "predicate": lambda row: "movers" in (row.get("source_tags") or [])},
        {"key": "no_movers", "label": "no movers", "predicate": lambda row: "movers" not in (row.get("source_tags") or [])},
        {"key": "promo", "label": "promo tag", "predicate": lambda row: "promo" in (row.get("source_tags") or [])},
    ]


def sweep_runtime_uncovered_shadow_candidates(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    min_completed: int = 2,
    max_features: int = 4,
) -> list[dict[str, Any]]:
    outcomes = _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
    uncovered_rows = [
        row
        for row in outcomes
        if row.get("gate_source") == "dex_ignition"
        and row.get("outcome_status") != "pending_1h"
        and not row_passes_precision_ignition_gate(row)
        and not row_passes_precision_capture_ignition_gate(row)
        and not row_passes_fast_mover_gate(row)
    ]
    catalog = _runtime_uncovered_shadow_feature_catalog()
    windows = _precision_completed_windows(uncovered_rows)
    seen_subsets: set[tuple[tuple[str, int], ...]] = set()
    results: list[dict[str, Any]] = []
    for size in range(1, max_features + 1):
        for combo in combinations(catalog, size):
            subset = [row for row in uncovered_rows if all(feature["predicate"](row) for feature in combo)]
            if len(subset) < int(min_completed):
                continue
            subset_key = tuple(sorted((str(row.get("pair_address") or ""), int(row.get("trigger_ts") or 0)) for row in subset))
            if subset_key in seen_subsets:
                continue
            seen_subsets.add(subset_key)
            summary = _summarize_candidate_outcomes(subset)
            results.append(
                {
                    "feature_keys": [str(feature["key"]) for feature in combo],
                    "feature_labels": [str(feature["label"]) for feature in combo],
                    **summary,
                    "sample_symbols": list(dict.fromkeys(str(row.get("symbol") or "?") for row in subset))[:5],
                    "window_stats": _window_outcome_stats(subset, windows=windows),
                }
            )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("hits") or 0),
            -int(row.get("misses") or 0),
            int(row.get("completed") or 0),
            -len(row.get("feature_keys") or []),
        ),
        reverse=True,
    )


def recommend_runtime_uncovered_shadow_candidate(sweep: list[dict[str, Any]]) -> dict[str, Any]:
    for row in sweep:
        recent_20 = row.get("window_stats") if isinstance(row.get("window_stats"), dict) else {}
        recent_20_hits = _safe_int((recent_20.get("recent_20") or {}).get("hits")) if isinstance(recent_20, dict) else 0
        if int(row.get("hits") or 0) >= 3 and int(row.get("misses") or 0) == 0 and recent_20_hits > 0:
            return row
    return {}


def row_in_precision_base_universe(row: dict[str, Any]) -> bool:
    settings = precision_ignition_gate_settings()
    return (
        _safe_float(row.get("liquidity_usd")) >= float(settings.get("liquidity_usd_min") or 0.0)
        and _safe_float(row.get("market_cap_usd")) <= float(settings.get("market_cap_usd_max") or 0.0)
        and _safe_int(row.get("m5_buys")) >= int(settings.get("m5_buys_min") or 0)
        and _safe_int(row.get("kols")) >= int(settings.get("kols_min") or 0)
    )


def sweep_precision_profiles(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    min_completed: int = 6,
) -> list[dict[str, Any]]:
    precision_rows = [
        row
        for row in _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
        if row.get("gate_source") == "dex_ignition" and row_in_precision_base_universe(row)
    ]
    results: list[dict[str, Any]] = []
    for mc_max, m5_min, m5_buys_min, kols_min, one_minute_diff_min in product(
        [12_000, 13_000, 14_000, 15_000, 18_000, 20_000],
        [30, 45, 60, 90, 120, 130, 140, 150, 160, 190],
        [2, 5, 8],
        [0, 1, 3, 6],
        [0, 20],
    ):
        subset = [
            row
            for row in precision_rows
            if _safe_float(row.get("market_cap_usd")) <= float(mc_max)
            and _safe_float(row.get("m5_change_pct")) >= float(m5_min)
            and _safe_int(row.get("m5_buys")) >= int(m5_buys_min)
            and _safe_int(row.get("kols")) >= int(kols_min)
            and _safe_float(row.get("one_minute_diff_pct")) >= float(one_minute_diff_min)
        ]
        completed = [row for row in subset if row.get("outcome_status") != "pending_1h"]
        if len(completed) < int(min_completed):
            continue
        hits = sum(1 for row in completed if row.get("success"))
        results.append(
            {
                "mc_max": float(mc_max),
                "m5_min": float(m5_min),
                "m5_buys_min": int(m5_buys_min),
                "kols_min": int(kols_min),
                "one_minute_diff_min": float(one_minute_diff_min),
                "total": len(subset),
                "completed": len(completed),
                "hits": hits,
                "misses": len(completed) - hits,
                "hit_rate_pct": round((hits / len(completed)) * 100.0, 2),
            }
        )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("completed") or 0),
            -float(row.get("mc_max") or 0.0),
            float(row.get("m5_min") or 0.0),
            -float(row.get("m5_buys_min") or 0.0),
            -int(row.get("kols_min") or 0),
            -float(row.get("one_minute_diff_min") or 0.0),
        ),
        reverse=True,
    )


def recommend_precision_profile(
    sweep: list[dict[str, Any]],
    baseline: dict[str, Any] | None = None,
    runtime_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    baseline_completed = int((baseline or {}).get("completed") or 0)
    if 0 < baseline_completed < 20:
        thresholds = [max(6, (baseline_completed + 1) // 2), 6]
    else:
        thresholds = [25, 20, 12]
    best_candidate = runtime_profile if isinstance(runtime_profile, dict) and runtime_profile else None
    seen: set[int] = set()
    for min_completed in thresholds:
        if min_completed in seen:
            continue
        seen.add(min_completed)
        filtered = [row for row in sweep if int(row.get("completed") or 0) >= min_completed]
        if filtered:
            candidate = filtered[0]
            if best_candidate is None:
                return candidate
            if float(candidate.get("hit_rate_pct") or 0.0) > float(best_candidate.get("hit_rate_pct") or 0.0):
                return candidate
            if (
                float(candidate.get("hit_rate_pct") or 0.0) == float(best_candidate.get("hit_rate_pct") or 0.0)
                and int(candidate.get("completed") or 0) > int(best_candidate.get("completed") or 0)
            ):
                return candidate
            return best_candidate
    if best_candidate is not None:
        return best_candidate
    return sweep[0] if sweep else {}


def build_runtime_precision_profile(precision_summary: dict[str, Any]) -> dict[str, Any]:
    settings = precision_ignition_gate_settings()
    return {
        "mc_max": float(settings.get("market_cap_usd_max") or 0.0),
        "m5_min": float(settings.get("m5_change_pct_min") or 0.0),
        "m5_buys_min": int(settings.get("m5_buys_min") or 0),
        "kols_min": int(settings.get("kols_min") or 0),
        "one_minute_diff_min": float(settings.get("one_minute_diff_pct_min") or 0.0),
        "gate_logic": str(settings.get("gate_logic") or ""),
        **precision_summary,
    }


def _precision_runtime_expansion_branches() -> list[dict[str, Any]]:
    return [
        {
            "branch_key": "promo_m5_20",
            "branch_label": "promo tag + m5>=20",
            "m5_min": 20.0,
            "require_tags": ["promo"],
        },
        {
            "branch_key": "high_kol_m5_30",
            "branch_label": "kols>=7 + m5>=30",
            "m5_min": 30.0,
            "kols_min": 7,
        },
        {
            "branch_key": "promo_or_high_kol_combo",
            "branch_label": "promo tag + m5>=20 OR kols>=7 + m5>=30",
            "any_of": ["promo_m5_20", "high_kol_m5_30"],
        },
    ]


def _row_matches_precision_runtime_expansion(
    row: dict[str, Any],
    branch_key: str,
    *,
    branch_defs: dict[str, dict[str, Any]],
) -> bool:
    branch = branch_defs.get(branch_key) or {}
    any_of = branch.get("any_of")
    if isinstance(any_of, list) and any_of:
        return any(_row_matches_precision_runtime_expansion(row, str(child), branch_defs=branch_defs) for child in any_of)
    if _safe_float(row.get("m5_change_pct")) < float(branch.get("m5_min") or 0.0):
        return False
    if _safe_float(row.get("one_minute_diff_pct")) < float(branch.get("one_minute_diff_min") or 0.0):
        return False
    if _safe_int(row.get("m5_buys")) < int(branch.get("m5_buys_min") or 0):
        return False
    if _safe_int(row.get("kols")) < int(branch.get("kols_min") or 0):
        return False
    required_tags = set(str(tag or "").strip() for tag in (branch.get("require_tags") or []))
    row_tags = set(str(tag or "").strip() for tag in (row.get("source_tags") or []))
    return required_tags.issubset(row_tags)


def sweep_precision_runtime_expansions(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
) -> list[dict[str, Any]]:
    precision_rows = [
        row
        for row in _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
        if row.get("gate_source") == "dex_ignition" and row_in_precision_base_universe(row)
    ]
    baseline_rows = [row for row in precision_rows if row_passes_precision_ignition_gate(row)]
    windows = _precision_completed_windows(precision_rows)
    branch_list = _precision_runtime_expansion_branches()
    branch_defs = {str(branch.get("branch_key") or ""): branch for branch in branch_list}
    results: list[dict[str, Any]] = []
    for branch in branch_list:
        branch_key = str(branch.get("branch_key") or "")
        subset = [
            row
            for row in precision_rows
            if row_passes_precision_ignition_gate(row)
            or _row_matches_precision_runtime_expansion(row, branch_key, branch_defs=branch_defs)
        ]
        added_rows = [row for row in subset if not row_passes_precision_ignition_gate(row)]
        results.append(
            {
                "branch_key": branch_key,
                "branch_label": str(branch.get("branch_label") or branch_key),
                "branch_m5_min": float(branch.get("m5_min") or 0.0),
                "branch_one_minute_diff_min": float(branch.get("one_minute_diff_min") or 0.0),
                "branch_m5_buys_min": int(branch.get("m5_buys_min") or 0),
                "branch_kols_min": int(branch.get("kols_min") or 0),
                "branch_require_tags": list(branch.get("require_tags") or []),
                "branch_any_of": list(branch.get("any_of") or []),
                **_summarize_candidate_outcomes(subset),
                "added_total": len(added_rows),
                **{f"added_{k}": v for k, v in _summarize_candidate_outcomes(added_rows).items()},
                "window_stats": _window_stats(subset, added_rows, windows=windows),
            }
        )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("hits") or 0),
            int(row.get("added_hits") or 0),
            -int(row.get("added_misses") or 0),
            -int(row.get("completed") or 0),
        ),
        reverse=True,
    )


def recommend_precision_runtime_expansion(
    sweep: list[dict[str, Any]],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    baseline_hit_rate = float((baseline or {}).get("hit_rate_pct") or 0.0)
    baseline_hits = int((baseline or {}).get("hits") or 0)
    baseline_completed = int((baseline or {}).get("completed") or 0)
    for row in sweep:
        recent_20 = (row.get("window_stats") or {}).get("recent_20") if isinstance(row.get("window_stats"), dict) else {}
        if (
            int(row.get("hits") or 0) > baseline_hits
            and int(row.get("completed") or 0) > baseline_completed
            and float(row.get("hit_rate_pct") or 0.0) >= baseline_hit_rate
            and int((recent_20 or {}).get("added_hits") or 0) > 0
        ):
            return row
    return {}


def sweep_precision_runtime_next_step_profiles(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    min_completed: int = 6,
) -> list[dict[str, Any]]:
    precision_rows = [
        row
        for row in _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
        if row.get("gate_source") == "dex_ignition" and row_in_precision_base_universe(row)
    ]
    settings = precision_ignition_gate_settings()
    results: list[dict[str, Any]] = []
    for m5_min, one_minute_diff_min in product([150, 160, 170, 180, 190, 200], [20, 30, 40, 50]):
        subset = [
            row
            for row in precision_rows
            if _safe_float(row.get("m5_change_pct")) >= float(m5_min)
            or _safe_float(row.get("one_minute_diff_pct")) >= float(one_minute_diff_min)
        ]
        completed = [row for row in subset if row.get("outcome_status") != "pending_1h"]
        if len(completed) < int(min_completed):
            continue
        hits = sum(1 for row in completed if row.get("success"))
        results.append(
            {
                "mc_max": float(settings.get("market_cap_usd_max") or 0.0),
                "m5_min": float(m5_min),
                "m5_buys_min": int(settings.get("m5_buys_min") or 0),
                "kols_min": int(settings.get("kols_min") or 0),
                "one_minute_diff_min": float(one_minute_diff_min),
                "gate_logic": str(settings.get("gate_logic") or ""),
                "total": len(subset),
                "completed": len(completed),
                "hits": hits,
                "misses": len(completed) - hits,
                "hit_rate_pct": round((hits / len(completed)) * 100.0, 2),
            }
        )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("hits") or 0),
            -int(row.get("misses") or 0),
            -int(row.get("completed") or 0),
            -float(row.get("m5_min") or 0.0),
            -float(row.get("one_minute_diff_min") or 0.0),
        ),
        reverse=True,
    )


def recommend_precision_runtime_next_step(
    sweep: list[dict[str, Any]],
    current_profile: dict[str, Any],
) -> dict[str, Any]:
    current_m5_min = float(current_profile.get("m5_min") or 0.0)
    current_one_minute_diff_min = float(current_profile.get("one_minute_diff_min") or 0.0)
    current_hit_rate = float(current_profile.get("hit_rate_pct") or 0.0)
    for row in sweep:
        if (
            float(row.get("hit_rate_pct") or 0.0) > current_hit_rate
            and (
                float(row.get("m5_min") or 0.0) > current_m5_min
                or float(row.get("one_minute_diff_min") or 0.0) > current_one_minute_diff_min
            )
            and float(row.get("m5_min") or 0.0) >= current_m5_min
            and float(row.get("one_minute_diff_min") or 0.0) >= current_one_minute_diff_min
        ):
            return row
    return {}


def recommend_precision_next_step(sweep: list[dict[str, Any]], current_profile: dict[str, Any]) -> dict[str, Any]:
    current_mc_max = float(current_profile.get("mc_max") or 0.0)
    current_m5_min = float(current_profile.get("m5_min") or 0.0)
    current_m5_buys_min = int(current_profile.get("m5_buys_min") or 0)
    current_kols_min = int(current_profile.get("kols_min") or 0)
    current_one_minute_diff_min = float(current_profile.get("one_minute_diff_min") or 0.0)

    current_hit_rate = float(current_profile.get("hit_rate_pct") or 0.0)
    stricter_rows = [
        row
        for row in sweep
        if float(row.get("mc_max") or 0.0) <= current_mc_max
        and float(row.get("m5_min") or 0.0) >= current_m5_min
        and int(row.get("m5_buys_min") or 0) >= current_m5_buys_min
        and int(row.get("kols_min") or 0) >= current_kols_min
        and float(row.get("one_minute_diff_min") or 0.0) >= current_one_minute_diff_min
        and float(row.get("hit_rate_pct") or 0.0) > current_hit_rate
        and (
            float(row.get("mc_max") or 0.0) < current_mc_max
            or float(row.get("m5_min") or 0.0) > current_m5_min
            or int(row.get("m5_buys_min") or 0) > current_m5_buys_min
            or int(row.get("kols_min") or 0) > current_kols_min
            or float(row.get("one_minute_diff_min") or 0.0) > current_one_minute_diff_min
        )
    ]
    for min_completed in (20, 15, 12):
        filtered = [row for row in stricter_rows if int(row.get("completed") or 0) >= min_completed]
        if filtered:
            return filtered[0]
    return stricter_rows[0] if stricter_rows else {}


def sweep_precision_momentum_overlay_profiles(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    min_completed: int = 2,
) -> list[dict[str, Any]]:
    precision_rows = [
        row
        for row in _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
        if row.get("gate_source") == "dex_ignition" and row_passes_precision_ignition_gate(row)
    ]
    results: list[dict[str, Any]] = []
    for one_minute_diff_min, m5_min, m5_buys_min in product([20, 30, 50], [30, 45, 60], [2, 5, 8]):
        subset = [
            row
            for row in precision_rows
            if _safe_float(row.get("one_minute_diff_pct")) >= float(one_minute_diff_min)
            and _safe_float(row.get("m5_change_pct")) >= float(m5_min)
            and _safe_int(row.get("m5_buys")) >= int(m5_buys_min)
        ]
        completed = [row for row in subset if row.get("outcome_status") != "pending_1h"]
        if len(completed) < int(min_completed):
            continue
        hits = sum(1 for row in completed if row.get("success"))
        results.append(
            {
                "one_minute_diff_min": float(one_minute_diff_min),
                "m5_min": float(m5_min),
                "m5_buys_min": int(m5_buys_min),
                "total": len(subset),
                "completed": len(completed),
                "hits": hits,
                "misses": len(completed) - hits,
                "hit_rate_pct": round((hits / len(completed)) * 100.0, 2),
            }
        )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("completed") or 0),
            float(row.get("one_minute_diff_min") or 0.0),
            float(row.get("m5_min") or 0.0),
            float(row.get("m5_buys_min") or 0.0),
        ),
        reverse=True,
    )


def recommend_precision_momentum_overlay(
    sweep: list[dict[str, Any]],
    baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    baseline_hit_rate = float((baseline or {}).get("hit_rate_pct") or 0.0)
    for min_completed in (4, 3, 2):
        filtered = [row for row in sweep if int(row.get("completed") or 0) >= min_completed]
        if filtered:
            candidate = filtered[0]
            return candidate if float(candidate.get("hit_rate_pct") or 0.0) > baseline_hit_rate else {}
    if not sweep:
        return {}
    candidate = sweep[0]
    return candidate if float(candidate.get("hit_rate_pct") or 0.0) > baseline_hit_rate else {}


def build_enter_100_promotion_summary(
    profile_groups: dict[str, list[dict[str, Any]]],
    *,
    min_completed: int = ENTER_100_MIN_COMPLETED,
) -> dict[str, Any]:
    approved: list[dict[str, Any]] = []
    shadow_100_under_sample: list[dict[str, Any]] = []
    rejected_count = 0
    for source_system, profiles in profile_groups.items():
        for profile in profiles:
            promoted = _enter_100_profile(source_system=source_system, profile=profile)
            if promoted["hit_rate_pct"] == 100.0 and promoted["misses"] == 0:
                if promoted["completed"] >= int(min_completed):
                    approved.append(promoted)
                else:
                    shadow_100_under_sample.append(promoted)
            else:
                rejected_count += 1
    approved = sorted(approved, key=_enter_100_sort_key, reverse=True)
    shadow_100_under_sample = sorted(shadow_100_under_sample, key=_enter_100_sort_key, reverse=True)
    return {
        "target_hit_rate_pct": 100.0,
        "min_completed": int(min_completed),
        "approved": approved[:10],
        "recommended": approved[0] if approved else {},
        "shadow_100_under_sample": shadow_100_under_sample[:10],
        "rejected_count": rejected_count,
    }


def _enter_100_profile(*, source_system: str, profile: dict[str, Any]) -> dict[str, Any]:
    completed = _safe_int(profile.get("completed"))
    hits = _safe_int(profile.get("hits"))
    misses = _safe_int(profile.get("misses"))
    if completed and hits and not misses:
        misses = max(0, completed - hits)
    hit_rate = round((hits / completed) * 100.0, 2) if completed else _safe_float(profile.get("hit_rate_pct"))
    promoted = dict(profile)
    promoted.update(
        {
            "source_system": str(source_system),
            "alert_action": "ENTER_100",
            "completed": completed,
            "hits": hits,
            "misses": misses,
            "hit_rate_pct": hit_rate,
        }
    )
    return promoted


def _enter_100_sort_key(profile: dict[str, Any]) -> tuple[Any, ...]:
    return (
        _safe_int(profile.get("completed")),
        _safe_int(profile.get("hits")),
        _safe_int(profile.get("total")),
        str(profile.get("source_system") or ""),
    )


def sweep_ignition_profiles(
    candidates: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    min_completed: int = 15,
) -> list[dict[str, Any]]:
    ignition_rows = [
        row
        for row in _load_candidate_outcomes(candidates, store=store, current_ts=current_ts)
        if row.get("gate_source") == "dex_ignition"
    ]
    results: list[dict[str, Any]] = []
    for m5_min, mc_max, kols_min in product([15, 30, 60], [20_000, 50_000, 100_000, 250_000, 100_000_000], [0, 1, 3, 6]):
        subset = [
            row
            for row in ignition_rows
            if _safe_float(row.get("m5_change_pct")) >= float(m5_min)
            and _safe_float(row.get("market_cap_usd")) <= float(mc_max)
            and _safe_int(row.get("kols")) >= int(kols_min)
        ]
        completed = [row for row in subset if row.get("outcome_status") != "pending_1h"]
        if len(completed) < int(min_completed):
            continue
        hits = sum(1 for row in completed if row.get("success"))
        results.append(
            {
                "m5_min": float(m5_min),
                "mc_max": float(mc_max),
                "kols_min": int(kols_min),
                "total": len(subset),
                "completed": len(completed),
                "hits": hits,
                "misses": len(completed) - hits,
                "hit_rate_pct": round((hits / len(completed)) * 100.0, 2),
            }
        )
    return sorted(
        results,
        key=lambda row: (
            float(row.get("hit_rate_pct") or 0.0),
            int(row.get("completed") or 0),
            -float(row.get("mc_max") or 0.0),
            float(row.get("m5_min") or 0.0),
            -int(row.get("kols_min") or 0),
        ),
        reverse=True,
    )


def recommend_ignition_profile(sweep: list[dict[str, Any]]) -> dict[str, Any]:
    for min_completed in (30, 20):
        filtered = [row for row in sweep if int(row.get("completed") or 0) >= min_completed]
        if filtered:
            return filtered[0]
    return sweep[0] if sweep else {}


def backfill_report_run_alerts(
    *,
    report_run_root: str | Path,
    db_path: str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    store = DexscreenStore(Path(db_path))
    candidates = iter_report_run_candidates(report_run_root)
    for candidate in candidates:
        store.record_alert(
            detector=str(candidate.get("gate_source") or "report_run"),
            pool_address=str(candidate.get("pair_address") or ""),
            token_address=str(candidate.get("token_address") or ""),
            trigger_ts=int(candidate.get("trigger_ts") or 0),
            market_cap_usd=_safe_float(candidate.get("market_cap_usd")),
            payload={
                "symbol": candidate.get("symbol"),
                "kols": _safe_int(candidate.get("kols")),
                "kol_hold_count": _safe_int(candidate.get("kol_hold_count")),
                "smart_wallet_count": _safe_int(candidate.get("smart_wallet_count")),
                "one_minute_diff_pct": _safe_float(candidate.get("one_minute_diff_pct")),
                "m5_change_pct": _safe_float(candidate.get("m5_change_pct")),
                "m5_buys": _safe_int(candidate.get("m5_buys")),
                "source_tags": list(candidate.get("source_tags") or []),
                "backtest_source": "report_run",
            },
        )
    snapshot_max_ts = _snapshot_max_ts(store)
    summary = store.summarize_alert_outcomes(current_ts=snapshot_max_ts)
    ignition_profile_sweep = sweep_ignition_profiles(candidates, store=store, current_ts=snapshot_max_ts)
    precision_profile_sweep = sweep_precision_profiles(candidates, store=store, current_ts=snapshot_max_ts)
    precision_runtime_next_step_sweep = sweep_precision_runtime_next_step_profiles(candidates, store=store, current_ts=snapshot_max_ts)
    precision_momentum_overlay = sweep_precision_momentum_overlay_profiles(candidates, store=store, current_ts=snapshot_max_ts)
    ignition_gate_comparison = build_ignition_gate_comparison(candidates, store=store, current_ts=snapshot_max_ts)
    precision_capture_gate_comparison = build_precision_capture_gate_comparison(candidates, store=store, current_ts=snapshot_max_ts)
    runtime_success_coverage_audit = build_runtime_success_coverage_audit(candidates, store=store, current_ts=snapshot_max_ts)
    runtime_uncovered_shadow_candidates = sweep_runtime_uncovered_shadow_candidates(candidates, store=store, current_ts=snapshot_max_ts)
    runtime_precision_profile = build_runtime_precision_profile(
        ignition_gate_comparison.get("precision") if isinstance(ignition_gate_comparison, dict) else {}
    )
    precision_runtime_expansion = sweep_precision_runtime_expansions(candidates, store=store, current_ts=snapshot_max_ts)
    recommended_precision_profile = recommend_precision_profile(
        precision_profile_sweep,
        baseline=ignition_gate_comparison.get("precision") if isinstance(ignition_gate_comparison, dict) else None,
        runtime_profile=runtime_precision_profile,
    )
    result = {
        "generated_at": int(time.time()),
        "report_run_root": str(Path(report_run_root)),
        "db_path": str(Path(db_path)),
        "candidate_alerts": len(candidates),
        "snapshot_max_ts": snapshot_max_ts,
        "summary": summary,
        "ignition_gate_comparison": ignition_gate_comparison,
        "precision_capture_gate_comparison": precision_capture_gate_comparison,
        "runtime_success_coverage_audit": runtime_success_coverage_audit,
        "runtime_uncovered_shadow_candidates_top": runtime_uncovered_shadow_candidates[:10],
        "recommended_runtime_uncovered_shadow_candidate": recommend_runtime_uncovered_shadow_candidate(runtime_uncovered_shadow_candidates),
        "ignition_profile_sweep_top": ignition_profile_sweep[:10],
        "recommended_ignition_profile": recommend_ignition_profile(ignition_profile_sweep),
        "precision_profile_sweep_top": precision_profile_sweep[:10],
        "recommended_precision_profile": recommended_precision_profile,
        "recommended_precision_next_step": recommend_precision_next_step(precision_profile_sweep, recommended_precision_profile),
        "recommended_precision_runtime_next_step": recommend_precision_runtime_next_step(
            precision_runtime_next_step_sweep,
            recommended_precision_profile,
        ),
        "precision_momentum_overlay_top": precision_momentum_overlay[:10],
        "recommended_precision_momentum_overlay": recommend_precision_momentum_overlay(
            precision_momentum_overlay,
            ignition_gate_comparison.get("precision") if isinstance(ignition_gate_comparison, dict) else {},
        ),
        "precision_runtime_expansion_top": precision_runtime_expansion[:10],
        "recommended_precision_runtime_expansion": recommend_precision_runtime_expansion(
            precision_runtime_expansion,
            ignition_gate_comparison.get("precision") if isinstance(ignition_gate_comparison, dict) else {},
        ),
    }
    result["enter_100_promotion"] = build_enter_100_promotion_summary(
        {
            "precision_profile": precision_profile_sweep,
            "precision_runtime_next_step": precision_runtime_next_step_sweep,
            "precision_momentum_overlay": precision_momentum_overlay,
            "precision_runtime_expansion": precision_runtime_expansion,
            "precision_capture": [precision_capture_gate_comparison.get("capture", {})],
            "runtime_uncovered_shadow": runtime_uncovered_shadow_candidates,
        }
    )
    if output_path is not None:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backfill real report runs into dexscreen alerts and summarize 1h outcomes")
    parser.add_argument("--report-run-root", type=Path, default=DEFAULT_REPORT_RUN_ROOT)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    result = backfill_report_run_alerts(
        report_run_root=args.report_run_root,
        db_path=args.db_path,
        output_path=args.output,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
