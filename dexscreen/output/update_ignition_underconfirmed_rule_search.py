from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUTPUT_ROOT = Path(__file__).resolve().parent
GOLD_HUNTER_ROOT = OUTPUT_ROOT / "gold_hunter"
DEFAULT_FN_REVIEW_PATH = GOLD_HUNTER_ROOT / "fn_review.jsonl"
DEFAULT_CANDIDATES_PATH = GOLD_HUNTER_ROOT / "candidates_seen.jsonl"
SUBFAMILY_IGNITION = "ignition_seen_holder_ready_but_underconfirmed"
SUBFAMILY_PREHOLDER = "pre_holder_not_ready_before_best_window"
SUBFAMILY_SOURCE_BLIND = "source_context_blind_spot"
SUBFAMILY_MIXED = "mixed_other_watch_reject"
MAX_MARKET_CAP = 100_000.0
MAX_ONE_MINUTE_DIFF_PCT = 10.0
MIN_LIQUIDITY_USD = 5_000.0
MIN_HOLDERS_EXCLUSIVE = 100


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


def _read_jsonl(path: Path | str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    file_path = Path(path)
    if not file_path.exists():
        return rows
    for line in file_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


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
    if first_holder <= MIN_HOLDERS_EXCLUSIVE:
        return SUBFAMILY_PREHOLDER
    if first_source == "ignition":
        return SUBFAMILY_IGNITION
    return SUBFAMILY_MIXED


def _load_positive_tokens(
    *,
    fn_review_path: Path | str,
    candidate_rows: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    fn_rows = [
        row
        for row in _read_jsonl(fn_review_path)
        if row.get("root_cause") == "other_watch_reject" and row.get("actionable")
    ]
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidate_rows:
        token = _address(row.get("token_address"))
        if token:
            histories[token].append(row)
    for rows in histories.values():
        rows.sort(key=lambda item: (_safe_int(item.get("seen_ts")), json.dumps(item, sort_keys=True, ensure_ascii=False)))

    positive_tokens: dict[str, dict[str, Any]] = {}
    cutoffs: dict[str, int] = {}
    for fn_row in fn_rows:
        token = _address(fn_row.get("token_address"))
        cutoff = _safe_int(fn_row.get("best_possible_alert_ts"))
        history = [row for row in histories.get(token) or [] if _safe_int(row.get("seen_ts")) <= cutoff]
        if not history:
            continue
        first_row = history[0]
        decisive_row = history[-1]
        if classify_other_watch_reject_subfamily(first_row, decisive_row) != SUBFAMILY_IGNITION:
            continue
        positive_tokens[token] = {
            "symbol": str(fn_row.get("symbol") or decisive_row.get("symbol") or "?"),
            "token_address": token,
        }
        cutoffs[token] = cutoff
    return positive_tokens, cutoffs


def _candidate_rule_definitions() -> list[dict[str, Any]]:
    return [
        {
            "profile": "broad_change",
            "min_market_cap_usd": 10_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 50.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": None,
            "min_m5_change_pct": None,
        },
        {
            "profile": "h1_or_h6_confirmation",
            "min_market_cap_usd": 20_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 60.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": 60.0,
            "min_m5_change_pct": None,
        },
        {
            "profile": "h1_or_h6_confirmation",
            "min_market_cap_usd": 20_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 60.0,
            "min_m5_buys": 6,
            "min_h1_or_h6_change_pct": 60.0,
            "min_m5_change_pct": None,
        },
        {
            "profile": "m5_confirmation",
            "min_market_cap_usd": 20_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 50.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": None,
            "min_m5_change_pct": 50.0,
        },
        {
            "profile": "h1_or_h6_confirmation",
            "min_market_cap_usd": 50_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 50.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": 50.0,
            "min_m5_change_pct": None,
        },
        {
            "profile": "h1_or_h6_confirmation",
            "min_market_cap_usd": 50_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 60.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": 60.0,
            "min_m5_change_pct": None,
        },
        {
            "profile": "broad_change",
            "min_market_cap_usd": 20_000.0,
            "max_market_cap_usd": MAX_MARKET_CAP,
            "min_change_pct": 40.0,
            "min_m5_buys": 5,
            "min_h1_or_h6_change_pct": None,
            "min_m5_change_pct": None,
        },
    ]


def _rule_matches(row: dict[str, Any], rule: dict[str, Any]) -> bool:
    hits = _gate_hits(row)
    if "dex_ignition" not in hits:
        return False
    if _primary_source(row) != "ignition":
        return False
    if _safe_int(_metric(row, "holder_count")) <= MIN_HOLDERS_EXCLUSIVE:
        return False
    if _safe_float(_metric(row, "liquidity_usd")) < MIN_LIQUIDITY_USD:
        return False
    if _safe_float(_metric(row, "one_minute_diff_pct")) > MAX_ONE_MINUTE_DIFF_PCT:
        return False
    market_cap = _safe_float(_metric(row, "market_cap_usd"))
    if not (rule["min_market_cap_usd"] <= market_cap <= rule["max_market_cap_usd"]):
        return False
    max_change = max(
        _safe_float(_metric(row, "m5_change_pct")),
        _safe_float(_metric(row, "h1_change_pct")),
        _safe_float(_metric(row, "h6_change_pct")),
    )
    if max_change < rule["min_change_pct"]:
        return False
    if _safe_int(_metric(row, "m5_buys") or _metric(row, "tx_buys_m5")) < rule["min_m5_buys"]:
        return False
    h1_or_h6_min = rule.get("min_h1_or_h6_change_pct")
    if h1_or_h6_min is not None and max(
        _safe_float(_metric(row, "h1_change_pct")),
        _safe_float(_metric(row, "h6_change_pct")),
    ) < h1_or_h6_min:
        return False
    m5_min = rule.get("min_m5_change_pct")
    if m5_min is not None and _safe_float(_metric(row, "m5_change_pct")) < m5_min:
        return False
    return True


def search_ignition_underconfirmed_candidate_rules(
    *,
    fn_review_path: Path | str = DEFAULT_FN_REVIEW_PATH,
    candidates_path: Path | str = DEFAULT_CANDIDATES_PATH,
    top_n: int = 10,
) -> dict[str, Any]:
    candidate_rows = _read_jsonl(candidates_path)
    positive_tokens, cutoffs = _load_positive_tokens(fn_review_path=fn_review_path, candidate_rows=candidate_rows)
    positive_token_set = set(positive_tokens)
    alerted_tokens = {
        _address(row.get("token_address"))
        for row in candidate_rows
        if row.get("decision") == "ALERT"
        or str(_raw(row).get("alert_action") or "").strip() == "ENTER_100"
        or str(_raw(row).get("alert_detector") or "").strip() == "ENTER_100"
    }

    evaluated_rules: list[dict[str, Any]] = []
    for rule in _candidate_rule_definitions():
        matched_tokens: set[str] = set()
        rescued_tokens: set[str] = set()
        for row in candidate_rows:
            token = _address(row.get("token_address"))
            if not token or not _rule_matches(row, rule):
                continue
            matched_tokens.add(token)
            cutoff = cutoffs.get(token)
            if cutoff and _safe_int(row.get("seen_ts")) <= cutoff:
                rescued_tokens.add(token)
        evaluated_rules.append(
            {
                **rule,
                "rescued_count": len(rescued_tokens),
                "rescued_symbols": [positive_tokens[token]["symbol"] for token in sorted(rescued_tokens)],
                "matched_token_count": len(matched_tokens),
                "extra_unalerted_token_count": len(matched_tokens - alerted_tokens - positive_token_set),
            }
        )

    def _specificity_score(item: dict[str, Any]) -> int:
        score = 0
        if item.get("min_h1_or_h6_change_pct") is not None:
            score += 1
        if item.get("min_m5_change_pct") is not None:
            score += 1
        return score

    evaluated_rules.sort(
        key=lambda item: (
            -int(item["rescued_count"]),
            int(item["extra_unalerted_token_count"]),
            int(item["matched_token_count"]),
            -_specificity_score(item),
            str(item["profile"]),
            float(item["min_market_cap_usd"]),
            float(item["min_change_pct"]),
            int(item["min_m5_buys"]),
        )
    )

    return {
        "generated_utc": _utc_now(),
        "positive_token_count": len(positive_token_set),
        "positive_symbols": [positive_tokens[token]["symbol"] for token in sorted(positive_tokens)],
        "rules": evaluated_rules[: max(1, int(top_n))],
    }


def render_ignition_underconfirmed_rule_search_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# Ignition Underconfirmed Candidate Rule Search",
        "",
        f"- generated_utc: {result.get('generated_utc')}",
        f"- positive_token_count: {result.get('positive_token_count')}",
        f"- positive_symbols: {result.get('positive_symbols')}",
        "",
    ]
    for rule in result.get("rules") or []:
        lines.extend(
            [
                f"## {rule['profile']}",
                f"- rescue: {rule['rescued_count']} {rule['rescued_symbols']}",
                f"- matched_token_count: {rule['matched_token_count']}",
                f"- extra_unalerted_token_count: {rule['extra_unalerted_token_count']}",
                f"- market_cap_usd: {rule['min_market_cap_usd']}..{rule['max_market_cap_usd']}",
                f"- min_change_pct: {rule['min_change_pct']}",
                f"- min_m5_buys: {rule['min_m5_buys']}",
                f"- min_h1_or_h6_change_pct: {rule['min_h1_or_h6_change_pct']}",
                f"- min_m5_change_pct: {rule['min_m5_change_pct']}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def write_ignition_underconfirmed_rule_search(
    *, result: dict[str, Any], output_path: Path | str | None = None
) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    output = Path(output_path) if output_path is not None else GOLD_HUNTER_ROOT / f"ignition_underconfirmed_rule_search_{stamp}.md"
    output.write_text(render_ignition_underconfirmed_rule_search_markdown(result), encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate candidate replay-only ENTER bridges for ignition underconfirmed historical FN rows.")
    parser.add_argument("--fn-review", default=str(DEFAULT_FN_REVIEW_PATH))
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES_PATH))
    parser.add_argument("--top-n", type=int, default=10)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    result = search_ignition_underconfirmed_candidate_rules(
        fn_review_path=args.fn_review,
        candidates_path=args.candidates,
        top_n=args.top_n,
    )
    output = write_ignition_underconfirmed_rule_search(result=result, output_path=args.output or None)
    print(output)


if __name__ == "__main__":
    main()
