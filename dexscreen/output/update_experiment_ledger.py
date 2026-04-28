from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dexscreen.output.update_live_goal_completion_audit import (
    DB_PATH,
    LIVE_STATE_PATH,
    load_live_api,
    load_strict_outcomes_by_experiment,
    load_strict_outcomes_by_gate,
)

OUTPUT = Path(__file__).resolve().parent / "experiment_ledger.json"


def _with_rates(stats: dict[str, Any]) -> dict[str, Any]:
    payload = dict(stats)
    completed = int(payload.get("completed_alerts") or 0)
    gold_hits = int(payload.get("gold_dog_hit_alerts") or 0)
    payload["gold_dog_hit_rate_pct"] = round((gold_hits / completed) * 100.0, 2) if completed > 0 else 0.0
    return payload


def _best_experiment(experiments: dict[str, dict[str, Any]]) -> dict[str, Any]:
    ranked: list[tuple[float, int, int, str]] = []
    for experiment_id, stats in experiments.items():
        completed = int(stats.get("completed_alerts") or 0)
        if completed <= 0:
            continue
        ranked.append(
            (
                float(stats.get("gold_dog_hit_rate_pct") or 0.0),
                int(stats.get("gold_dog_hit_alerts") or 0),
                completed,
                str(experiment_id),
            )
        )
    if not ranked:
        return {"experiment_id": "", "gold_dog_hit_rate_pct": 0.0, "completed_alerts": 0}
    _, _, _, experiment_id = max(ranked)
    stats = experiments[experiment_id]
    return {
        "experiment_id": experiment_id,
        "gold_dog_hit_rate_pct": float(stats.get("gold_dog_hit_rate_pct") or 0.0),
        "completed_alerts": int(stats.get("completed_alerts") or 0),
        "gold_dog_hit_alerts": int(stats.get("gold_dog_hit_alerts") or 0),
    }


def build_experiment_ledger(*, api_payload: dict[str, Any] | None = None, db_path: Path = DB_PATH) -> dict[str, Any]:
    api = api_payload if isinstance(api_payload, dict) else load_live_api()
    raw_experiments = load_strict_outcomes_by_experiment(db_path=db_path)
    experiments = {key: _with_rates(value) for key, value in raw_experiments.items()}
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "live_state_path": str(LIVE_STATE_PATH),
        "db_path": str(db_path),
        "strict_outcomes": dict(api.get("strict_outcomes") or {}),
        "report_queue": dict(api.get("report_queue") or api.get("queue") or {}),
        "adjudication_queue": dict(api.get("adjudication_queue") or {}),
        "adjudication_summary": dict(api.get("adjudication_summary") or {}),
        "live_gainer_recall_since_observer_start": dict(api.get("live_gainer_recall_since_observer_start") or {}),
        "live_gainer_recall_counterfactual_since_observer_start": dict(
            api.get("live_gainer_recall_counterfactual_since_observer_start") or {}
        ),
        "experiments": experiments,
        "by_gate": load_strict_outcomes_by_gate(db_path=db_path),
        "recommended_current_best_experiment": _best_experiment(experiments),
    }


def write_experiment_ledger(ledger: dict[str, Any], *, output_path: Path = OUTPUT) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def main() -> None:
    ledger = build_experiment_ledger()
    output_path = write_experiment_ledger(ledger)
    print(
        json.dumps(
            {
                "wrote": str(output_path),
                "generated_at_utc": ledger["generated_at_utc"],
                "recommended_current_best_experiment": ledger["recommended_current_best_experiment"],
                "experiment_count": len(ledger["experiments"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
