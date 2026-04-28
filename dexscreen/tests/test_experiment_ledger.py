from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path


def load_ledger_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_experiment_ledger.py"
    spec = importlib.util.spec_from_file_location("update_experiment_ledger", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_experiment_ledger_groups_formal_results_by_experiment(tmp_path) -> None:
    module = load_ledger_module()
    db_path = tmp_path / "dexscreen.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE alerts(detector TEXT, pool_address TEXT, token_address TEXT, trigger_ts INTEGER, market_cap_usd REAL, payload_json TEXT)"
    )
    conn.execute(
        "CREATE TABLE alert_outcomes("
        "detector TEXT, pool_address TEXT, trigger_ts INTEGER, "
        "status TEXT, success INTEGER, peak_market_cap_usd REAL, gain_pct REAL, holder_count INTEGER, gold_dog_success INTEGER, gold_dog_status TEXT, "
        "status_6h TEXT, success_6h INTEGER, peak_market_cap_usd_6h REAL, gain_pct_6h REAL, gold_dog_success_6h INTEGER, gold_dog_status_6h TEXT)"
    )
    conn.executemany(
        "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-a", "0xa", 1000, 25_000.0, json.dumps({"report_gate_source": "dex_ignition_precision", "strategy_experiment_id": "exp/a"})),
            ("ENTER_100", "0xpool-b", "0xb", 1100, 25_000.0, json.dumps({"report_gate_source": "ENTER_100", "strategy_experiment_id": "exp/b"})),
        ],
    )
    conn.executemany(
        "INSERT INTO alert_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("ENTER_100", "0xpool-a", 1000, "TP", 1, 130_000.0, 140.0, 150, 1, "gold", "TP", 1, 130_000.0, 140.0, 1, "gold"),
            ("ENTER_100", "0xpool-b", 1100, "FP", 0, 70_000.0, 10.0, 90, 0, "miss", "FP", 0, 70_000.0, 10.0, 0, "miss"),
        ],
    )
    conn.commit()
    conn.close()

    payload = {
        "strict_outcomes": {"gold_dog_hit_rate_pct": 50.0, "completed_alerts": 2},
        "report_queue": {"known": 4, "queued": 1},
        "adjudication_queue": {"known": 7, "queued": 2, "done": 3},
        "adjudication_summary": {"by_adjudicator_result": {"fast_prefetch_promote": 1}},
        "live_gainer_recall_since_observer_start": {"hit_rate_pct": 33.33, "hit_count": 1, "miss_count": 2},
        "live_gainer_recall_counterfactual_since_observer_start": {"counterfactual_fixed_count": 1, "still_open_actionable_count": 1},
    }

    ledger = module.build_experiment_ledger(api_payload=payload, db_path=db_path)

    assert ledger["strict_outcomes"]["completed_alerts"] == 2
    assert ledger["report_queue"]["known"] == 4
    assert ledger["adjudication_queue"]["done"] == 3
    assert ledger["adjudication_summary"]["by_adjudicator_result"]["fast_prefetch_promote"] == 1
    assert ledger["experiments"]["exp/a"]["gold_dog_hit_alerts"] == 1
    assert ledger["experiments"]["exp/b"]["hit_alerts"] == 0
    assert ledger["recommended_current_best_experiment"]["experiment_id"] == "exp/a"
    assert ledger["by_gate"]["dex_ignition_precision"]["total_alerts"] == 1


def test_write_experiment_ledger_writes_json(tmp_path) -> None:
    module = load_ledger_module()
    output_path = tmp_path / "experiment_ledger.json"
    ledger = {"generated_at_utc": "2026-04-27T00:00:00+00:00", "experiments": {"exp/a": {"total_alerts": 1}}}

    written = module.write_experiment_ledger(ledger, output_path=output_path)

    assert written == output_path
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved["experiments"]["exp/a"]["total_alerts"] == 1


def test_default_experiment_ledger_output_is_anchored_to_module_dir() -> None:
    module = load_ledger_module()

    assert module.OUTPUT == Path(module.__file__).resolve().parent / "experiment_ledger.json"
