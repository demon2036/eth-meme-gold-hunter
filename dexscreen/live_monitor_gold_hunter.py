from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _load_jsonl(path: Path, *, limit: int = 20) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
        if len(rows) >= limit:
            break
    return rows


def load_gold_hunter_export(output_dir: str | Path) -> dict[str, Any]:
    output = Path(output_dir)
    state = _load_json(output / "state.json")
    metrics = _load_json(output / "metrics.json")
    if not state and not metrics:
        return {"ok": False, "output_dir": str(output), "error": "missing_gold_hunter_export"}
    settled = int(metrics.get("settled_tp") or 0) + int(metrics.get("settled_fp") or 0)
    snapshot_gold_alerts = _load_jsonl(output / "snapshot_gold_alerts.jsonl")
    return {
        "ok": True,
        "output_dir": str(output),
        "strategy_version": metrics.get("strategy_version") or state.get("strategy_version") or "",
        "formal_alerts": int(metrics.get("total_formal_alerts") or 0),
        "open_alerts": int(metrics.get("open_alerts") or 0),
        "settled_alerts": settled,
        "achievers_seen": int(metrics.get("achievers_seen_count") or 0),
        "snapshot_gold_alerts_count": int(metrics.get("snapshot_gold_alerts_count") or len(snapshot_gold_alerts)),
        "snapshot_gold_uncovered_count": int(metrics.get("snapshot_gold_uncovered_count") or len(snapshot_gold_alerts)),
        "top_snapshot_gold_alerts": snapshot_gold_alerts,
        "candidate_rows_appended": 0,
        "fn_rows_appended": 0,
        "state": state,
        "metrics": metrics,
    }
