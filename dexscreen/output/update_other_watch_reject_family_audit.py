from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dexscreen.live_monitor import enter_100_blockers


OUTPUT_ROOT = Path(__file__).resolve().parent
GOLD_HUNTER_ROOT = OUTPUT_ROOT / "gold_hunter"
DEFAULT_FN_REVIEW_PATH = GOLD_HUNTER_ROOT / "fn_review.jsonl"
DEFAULT_CANDIDATES_PATH = GOLD_HUNTER_ROOT / "candidates_seen.jsonl"
SUBFAMILY_IGNITION = "ignition_seen_holder_ready_but_underconfirmed"
SUBFAMILY_PREHOLDER = "pre_holder_not_ready_before_best_window"
SUBFAMILY_SOURCE_BLIND = "source_context_blind_spot"
SUBFAMILY_MIXED = "mixed_other_watch_reject"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _address(value: Any) -> str:
    return str(value or "").strip().lower()


def _load_other_watch_reject_rows(fn_review_path: Path | str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    path = Path(fn_review_path)
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("root_cause") != "other_watch_reject" or not row.get("actionable"):
            continue
        row = dict(row)
        row["token_address"] = _address(row.get("token_address"))
        row["best_possible_alert_ts"] = _safe_int(row.get("best_possible_alert_ts"))
        rows.append(row)
    rows.sort(key=lambda item: (int(item.get("best_possible_alert_ts") or 0), str(item.get("symbol") or "?")))
    return rows


def _load_candidate_histories(
    *,
    candidates_path: Path | str,
    token_cutoffs: dict[str, int],
) -> dict[str, list[dict[str, Any]]]:
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    path = Path(candidates_path)
    if not path.exists():
        return histories
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        token = _address(row.get("token_address"))
        cutoff = token_cutoffs.get(token)
        if cutoff is None:
            continue
        seen_ts = _safe_int(row.get("seen_ts"))
        if seen_ts <= 0 or seen_ts > cutoff:
            continue
        histories[token].append(row)
    for rows in histories.values():
        rows.sort(key=lambda item: (_safe_int(item.get("seen_ts")), json.dumps(item, sort_keys=True, ensure_ascii=False)))
    return histories


def _raw(row: dict[str, Any]) -> dict[str, Any]:
    payload = row.get("raw_context_snapshot")
    return dict(payload) if isinstance(payload, dict) else {}


def _primary_source(row: dict[str, Any]) -> str:
    return str(_raw(row).get("primary_source") or "").strip()


def _gate_hits(row: dict[str, Any]) -> list[str]:
    hits = _raw(row).get("report_gate_hits") or []
    if not isinstance(hits, list):
        return []
    result: list[str] = []
    for value in hits:
        gate = str(value or "").strip()
        if gate and gate not in result:
            result.append(gate)
    return result


def _reason(row: dict[str, Any]) -> str:
    for value in (row.get("no_alert_reason"), row.get("model_judgment_summary")):
        text = str(value or "").strip()
        if text:
            return text
    raw = _raw(row)
    for value in (raw.get("forward_audit_action"), raw.get("alert_action"), raw.get("report_gate_source")):
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _metric(row: dict[str, Any], key: str) -> Any:
    raw = _raw(row)
    if raw.get(key) not in (None, ""):
        return raw.get(key)
    return row.get(key)


def classify_other_watch_reject_subfamily(first_row: dict[str, Any], decisive_row: dict[str, Any]) -> str:
    first_source = _primary_source(first_row)
    first_holder = _safe_int(_metric(first_row, "holder_count"))
    decisive_source = _primary_source(decisive_row)
    decisive_hits = _gate_hits(decisive_row)
    if not decisive_hits and decisive_source in {"movers", "promo"}:
        return SUBFAMILY_SOURCE_BLIND
    if first_holder <= 100:
        return SUBFAMILY_PREHOLDER
    if first_source == "ignition":
        return SUBFAMILY_IGNITION
    return SUBFAMILY_MIXED


def _row_for_blockers(row: dict[str, Any]) -> dict[str, Any]:
    raw = _raw(row)
    return {
        "source_tags": raw.get("source_tags") or row.get("source_tags") or [],
        "report_gate_hits": _gate_hits(row),
        "market_cap_usd": _metric(row, "market_cap_usd"),
        "liquidity_usd": _metric(row, "liquidity_usd"),
        "holder_count": _metric(row, "holder_count"),
        "m5_change_pct": _metric(row, "m5_change_pct"),
        "h1_change_pct": _metric(row, "h1_change_pct"),
        "h6_change_pct": _metric(row, "h6_change_pct"),
        "one_minute_diff_pct": _metric(row, "one_minute_diff_pct"),
        "m5_buys": _metric(row, "m5_buys"),
        "tx_buys_m5": _metric(row, "tx_buys_m5"),
        "kols": _metric(row, "kols"),
        "kol_hold_count": _metric(row, "kol_hold_count"),
    }


def build_other_watch_reject_family_audit(
    *,
    fn_review_path: Path | str = DEFAULT_FN_REVIEW_PATH,
    candidates_path: Path | str = DEFAULT_CANDIDATES_PATH,
) -> dict[str, Any]:
    family_rows = _load_other_watch_reject_rows(fn_review_path)
    token_cutoffs = {row["token_address"]: int(row["best_possible_alert_ts"]) for row in family_rows}
    histories = _load_candidate_histories(candidates_path=candidates_path, token_cutoffs=token_cutoffs)

    rows: list[dict[str, Any]] = []
    missing_history_count = 0
    subfamily_counts: Counter[str] = Counter()
    first_source_counts: Counter[str] = Counter()
    decisive_source_counts: Counter[str] = Counter()
    blocker_counts: Counter[str] = Counter()

    for family_row in family_rows:
        token = family_row["token_address"]
        history = histories.get(token) or []
        if not history:
            missing_history_count += 1
            continue
        first_row = history[0]
        decisive_row = history[-1]
        subfamily = classify_other_watch_reject_subfamily(first_row, decisive_row)
        blockers = enter_100_blockers(_row_for_blockers(decisive_row))
        first_source = _primary_source(first_row)
        decisive_source = _primary_source(decisive_row)
        row = {
            "fn_id": family_row.get("fn_id") or "",
            "symbol": str(family_row.get("symbol") or decisive_row.get("symbol") or "?"),
            "token_address": token,
            "best_possible_alert_ts": int(family_row.get("best_possible_alert_ts") or 0),
            "subfamily": subfamily,
            "first_source": first_source,
            "first_reason": _reason(first_row),
            "first_gate_hits": _gate_hits(first_row),
            "first_holder_count": _safe_int(_metric(first_row, "holder_count")),
            "first_market_cap_usd": _safe_float(_metric(first_row, "market_cap_usd")),
            "decisive_source": decisive_source,
            "decisive_reason": _reason(decisive_row),
            "decisive_gate_hits": _gate_hits(decisive_row),
            "decisive_holder_count": _safe_int(_metric(decisive_row, "holder_count")),
            "decisive_market_cap_usd": _safe_float(_metric(decisive_row, "market_cap_usd")),
            "decisive_m5_change_pct": _safe_float(_metric(decisive_row, "m5_change_pct")),
            "decisive_h1_change_pct": _safe_float(_metric(decisive_row, "h1_change_pct")),
            "decisive_h6_change_pct": _safe_float(_metric(decisive_row, "h6_change_pct")),
            "decisive_m5_buys": _safe_int(_metric(decisive_row, "m5_buys") or _metric(decisive_row, "tx_buys_m5")),
            "decisive_one_minute_diff_pct": _safe_float(_metric(decisive_row, "one_minute_diff_pct")),
            "decisive_blockers": blockers,
        }
        rows.append(row)
        subfamily_counts[subfamily] += 1
        first_source_counts[first_source or ""] += 1
        decisive_source_counts[decisive_source or ""] += 1
        blocker_counts.update(blockers)

    return {
        "generated_utc": _utc_now(),
        "family_count": len(rows),
        "missing_history_count": missing_history_count,
        "subfamily_counts": dict(subfamily_counts),
        "first_source_counts": dict(first_source_counts),
        "decisive_source_counts": dict(decisive_source_counts),
        "blocker_counts": dict(blocker_counts),
        "rows": rows,
    }


def render_other_watch_reject_family_audit_markdown(audit: dict[str, Any]) -> str:
    lines = [
        "# Other Watch Reject Subfamily Audit",
        "",
        f"- generated_utc: {audit.get('generated_utc')}",
        f"- family_count: {audit.get('family_count')}",
        f"- missing_history_count: {audit.get('missing_history_count')}",
        f"- subfamily_counts: {audit.get('subfamily_counts')}",
        f"- first_source_counts: {audit.get('first_source_counts')}",
        f"- decisive_source_counts: {audit.get('decisive_source_counts')}",
        f"- blocker_counts: {audit.get('blocker_counts')}",
        "",
        "## Working read",
        "- `ignition_seen_holder_ready_but_underconfirmed`: token 已被 ignition 看见且 holder 已经 >100，但 decisive window 里仍缺 formal ENTER 所需确认，属于最值得进一步研究的策略类缺口。",
        "- `pre_holder_not_ready_before_best_window`: decisive window 之前 holder 还没过 100，更像 pre-holder 提前看到但尚未成熟，不应简单视为 formal ENTER 漏发。",
        "- `source_context_blind_spot`: decisive window 的行缺少 ignition/rank gate context，常见于 movers/promo 单源上下文不足，这更像 source / merge 可见性问题而不是单个 ENTER 阈值问题。",
        "",
    ]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in audit.get("rows") or []:
        grouped[str(row.get("subfamily") or "")].append(row)
    for subfamily in (
        SUBFAMILY_IGNITION,
        SUBFAMILY_PREHOLDER,
        SUBFAMILY_SOURCE_BLIND,
        SUBFAMILY_MIXED,
    ):
        items = grouped.get(subfamily) or []
        if not items:
            continue
        lines.append(f"## {subfamily} ({len(items)})")
        for row in items:
            lines.extend(
                [
                    f"- {row['symbol']} `{row['token_address']}`",
                    f"  - first: source `{row['first_source']}` reason `{row['first_reason']}` mc `{row['first_market_cap_usd']}` holders `{row['first_holder_count']}` hits {row['first_gate_hits']}",
                    f"  - decisive: source `{row['decisive_source']}` reason `{row['decisive_reason']}` mc `{row['decisive_market_cap_usd']}` holders `{row['decisive_holder_count']}` m5 `{row['decisive_m5_change_pct']}` h1 `{row['decisive_h1_change_pct']}` h6 `{row['decisive_h6_change_pct']}` buys `{row['decisive_m5_buys']}` 1m `{row['decisive_one_minute_diff_pct']}` hits {row['decisive_gate_hits']}",
                    f"  - decisive_blockers: {row['decisive_blockers']}",
                ]
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_other_watch_reject_family_audit(
    *, audit: dict[str, Any], output_path: Path | str | None = None
) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    output = Path(output_path) if output_path is not None else GOLD_HUNTER_ROOT / f"other_watch_reject_subfamily_audit_{stamp}.md"
    output.write_text(render_other_watch_reject_family_audit_markdown(audit), encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify actionable historical other_watch_reject FN rows into narrower subfamilies.")
    parser.add_argument("--fn-review", default=str(DEFAULT_FN_REVIEW_PATH))
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES_PATH))
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    audit = build_other_watch_reject_family_audit(
        fn_review_path=args.fn_review,
        candidates_path=args.candidates,
    )
    output = write_other_watch_reject_family_audit(audit=audit, output_path=args.output or None)
    print(output)


if __name__ == "__main__":
    main()
