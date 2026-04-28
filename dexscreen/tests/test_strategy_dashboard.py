from __future__ import annotations

import json
import sqlite3
import subprocess
from pathlib import Path

from dexscreen.strategy_dashboard_frontend import render_strategy_dashboard_index
from dexscreen.strategy_dashboard import StrategySpec, infer_primary_repo_root, load_process_snapshot, load_strategy_detail


ALERTS_SCHEMA = """
CREATE TABLE alerts(
  detector TEXT,
  pool_address TEXT,
  token_address TEXT,
  trigger_ts INTEGER,
  market_cap_usd REAL,
  payload_json TEXT
)
"""

OUTCOMES_SCHEMA = """
CREATE TABLE alert_outcomes(
  detector TEXT,
  pool_address TEXT,
  trigger_ts INTEGER,
  window_end_ts INTEGER,
  status TEXT,
  success INTEGER,
  peak_market_cap_usd REAL,
  peak_market_cap_ts INTEGER,
  gain_pct REAL,
  evaluated_at_ts INTEGER,
  holder_count INTEGER,
  gold_dog_success INTEGER,
  gold_dog_status TEXT,
  window_end_ts_6h INTEGER,
  status_6h TEXT,
  success_6h INTEGER,
  peak_market_cap_usd_6h REAL,
  peak_market_cap_ts_6h INTEGER,
  gain_pct_6h REAL,
  evaluated_at_ts_6h INTEGER,
  gold_dog_success_6h INTEGER,
  gold_dog_status_6h TEXT
)
"""

SNAPSHOTS_SCHEMA = """
CREATE TABLE snapshots(
  pool_address TEXT,
  ts INTEGER,
  token_address TEXT,
  symbol TEXT,
  token_name TEXT,
  price_usd REAL,
  market_cap_usd REAL,
  fdv_usd REAL,
  liquidity_usd REAL,
  volume_m5_usd REAL,
  volume_h1_usd REAL,
  price_change_m5_pct REAL,
  price_change_h1_pct REAL,
  price_change_h6_pct REAL,
  tx_buys_m5 INTEGER,
  tx_sells_m5 INTEGER,
  normalized_total_supply REAL,
  raw_json TEXT,
  holder_count INTEGER,
  kols INTEGER,
  kol_hold_count INTEGER,
  smart_wallet_count INTEGER,
  report_priority_score REAL,
  has_kol_holders INTEGER,
  debot_status TEXT,
  debot_url TEXT
)
"""


def _seed_strategy_db(path: Path) -> None:
    con = sqlite3.connect(path)
    cur = con.cursor()
    cur.executescript(ALERTS_SCHEMA)
    cur.executescript(OUTCOMES_SCHEMA)
    cur.executescript(SNAPSHOTS_SCHEMA)

    payload_hit = {
        "symbol": "ALPHA",
        "strategy_branch": "exp/demo",
        "strategy_experiment_id": "exp.demo",
        "adjudicator_mode": "demo_mode",
        "decision_path": "quant_formal",
        "adjudicator_result": "not_run",
        "candidate_class": "hard_pass",
        "kols": 1,
        "holder_count": 155,
        "smart_wallet_count": 0,
        "m5_change_pct": 74.5,
        "one_minute_diff_pct": 12.4,
    }
    payload_miss = {
        "symbol": "BETA",
        "strategy_branch": "exp/demo",
        "strategy_experiment_id": "exp.demo",
        "adjudicator_mode": "demo_mode",
        "decision_path": "quant_formal->pending_narrative",
        "adjudicator_result": "pending",
        "candidate_class": "boundary_formal",
        "kols": 4,
        "holder_count": 121,
        "smart_wallet_count": 1,
        "m5_change_pct": 19.7,
        "one_minute_diff_pct": 4.5,
    }
    payload_pending = {
        "symbol": "GAMMA",
        "strategy_branch": "exp/demo",
        "strategy_experiment_id": "exp.demo",
        "adjudicator_mode": "demo_mode",
        "decision_path": "quant_formal",
        "adjudicator_result": "not_run",
        "candidate_class": "hard_pass",
        "kols": 0,
        "holder_count": 202,
        "smart_wallet_count": 0,
        "m5_change_pct": 41.2,
        "one_minute_diff_pct": 8.3,
    }
    payload_other = {
        "symbol": "OTHER",
        "strategy_branch": "exp/other",
        "strategy_experiment_id": "exp.other",
        "adjudicator_mode": "other_mode",
        "decision_path": "quant_formal",
        "adjudicator_result": "not_run",
        "candidate_class": "hard_pass",
        "kols": 0,
        "holder_count": 99,
        "smart_wallet_count": 0,
        "m5_change_pct": 88.0,
        "one_minute_diff_pct": 21.0,
    }

    alerts = [
        ("ENTER_100", "0xpool-alpha", "0xtoken-alpha", 1_700_000_100, 51_000.0, json.dumps(payload_hit)),
        ("ENTER_100", "0xpool-beta", "0xtoken-beta", 1_700_000_200, 37_500.0, json.dumps(payload_miss)),
        ("ENTER_100", "0xpool-gamma", "0xtoken-gamma", 1_700_000_300, 92_000.0, json.dumps(payload_pending)),
        ("ENTER_100", "0xpool-other", "0xtoken-other", 1_700_000_400, 18_000.0, json.dumps(payload_other)),
    ]
    cur.executemany("INSERT INTO alerts VALUES (?,?,?,?,?,?)", alerts)

    outcomes = [
        ("ENTER_100", "0xpool-alpha", 1_700_000_100, 0, "hit_100", 1, 171_000.0, 1_700_000_130, 235.29, 0, 155, 1, "gold_dog_hit", 0, "hit_100", 1, 211_000.0, 1_700_000_180, 313.73, 0, 1, "gold_dog_hit"),
        ("ENTER_100", "0xpool-beta", 1_700_000_200, 0, "miss_100", 0, 49_000.0, 1_700_000_240, 30.67, 0, 121, 0, "price_miss", 0, "miss_100", 0, 61_000.0, 1_700_000_290, 62.67, 0, 0, "price_miss"),
        ("ENTER_100", "0xpool-gamma", 1_700_000_300, 0, "pending_1h", 0, 94_500.0, 1_700_000_330, 2.72, 0, 202, 0, "pending_1h", 0, "pending_6h", 0, 94_500.0, 1_700_000_330, 2.72, 0, 0, "pending_6h"),
        ("ENTER_100", "0xpool-other", 1_700_000_400, 0, "hit_100", 1, 38_000.0, 1_700_000_450, 111.11, 0, 99, 1, "gold_dog_hit", 0, "hit_100", 1, 50_000.0, 1_700_000_480, 177.78, 0, 1, "gold_dog_hit"),
    ]
    cur.executemany("INSERT INTO alert_outcomes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", outcomes)

    snapshots = [
        ("0xpool-alpha", 1_700_000_090, "0xtoken-alpha", "ALPHA", "Alpha", 0.0, 51_000.0, 51_000.0, 12_000.0, 0.0, 0.0, 74.5, 0.0, 0.0, 0, 0, 0.0, "{}", 155, 1, 0, 0, 0.0, 1, "ok", "https://app.debot.ai/token/eth/0xtoken-alpha"),
        ("0xpool-beta", 1_700_000_190, "0xtoken-beta", "BETA", "Beta", 0.0, 37_500.0, 37_500.0, 9_500.0, 0.0, 0.0, 19.7, 0.0, 0.0, 0, 0, 0.0, "{}", 121, 4, 1, 1, 0.0, 1, "ok", "https://app.debot.ai/token/eth/0xtoken-beta"),
        ("0xpool-gamma", 1_700_000_290, "0xtoken-gamma", "GAMMA", "Gamma", 0.0, 92_000.0, 92_000.0, 25_000.0, 0.0, 0.0, 41.2, 0.0, 0.0, 0, 0, 0.0, "{}", 202, 0, 0, 0, 0.0, 0, "ok", "https://app.debot.ai/token/eth/0xtoken-gamma"),
        ("0xpool-other", 1_700_000_390, "0xtoken-other", "OTHER", "Other", 0.0, 18_000.0, 18_000.0, 6_200.0, 0.0, 0.0, 88.0, 0.0, 0.0, 0, 0, 0.0, "{}", 99, 0, 0, 0, 0.0, 0, "ok", "https://app.debot.ai/token/eth/0xtoken-other"),
    ]
    cur.executemany("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", snapshots)
    con.commit()
    con.close()


def test_load_strategy_detail_filters_branch_rows_and_computes_acc(tmp_path: Path) -> None:
    db_path = tmp_path / "dashboard.db"
    _seed_strategy_db(db_path)
    spec = StrategySpec(
        id="demo",
        label="Demo",
        description="demo strategy",
        port=39083,
        api_live_url="http://127.0.0.1:39083/api/live",
        db_path=db_path,
        audit_path=tmp_path / "live_goal_completion_audit.json",
        output_root=tmp_path,
        strategy_branch="exp/demo",
        strategy_experiment_id="exp.demo",
        adjudicator_mode="demo_mode",
    )

    detail = load_strategy_detail(
        spec,
        live_snapshot={
            "runtime_status": "ok",
            "last_refresh_at": 1_700_001_000,
            "scan_interval_sec": 40,
            "queue": {"depth": 4, "queued": 2, "running": 1, "done": 10, "failed": 0, "known": 12},
            "board": [{"symbol": "ALPHA"}, {"symbol": "BETA"}, {"symbol": "GAMMA"}],
        },
        limit=20,
    )

    assert detail["summary"]["total_alerts"] == 3
    assert detail["summary"]["completed_alerts"] == 2
    assert detail["summary"]["pending_alerts"] == 1
    assert detail["summary"]["gold_hits"] == 1
    assert detail["summary"]["true_acc_pct"] == 50.0
    assert detail["summary"]["completed_alerts_6h"] == 2
    assert detail["summary"]["gold_hits_6h"] == 1
    assert detail["summary"]["true_acc_6h_pct"] == 50.0
    assert [row["symbol"] for row in detail["alerts"]] == ["GAMMA", "BETA", "ALPHA"]
    assert all(row["strategy_branch"] == "exp/demo" for row in detail["alerts"])
    assert detail["alerts"][1]["debot_url"] == "https://app.debot.ai/token/eth/0xtoken-beta"
    assert detail["runtime"]["queue"]["depth"] == 4
    assert detail["runtime"]["live_board_count"] == 3


def test_load_strategy_detail_handles_unbootstrapped_db_gracefully(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    sqlite3.connect(db_path).close()
    spec = StrategySpec(
        id="empty",
        label="Empty",
        description="not bootstrapped yet",
        port=39084,
        api_live_url="http://127.0.0.1:39084/api/live",
        db_path=db_path,
        audit_path=tmp_path / "live_goal_completion_audit.json",
        output_root=tmp_path,
        strategy_branch="exp/empty",
        strategy_experiment_id="exp.empty",
    )

    detail = load_strategy_detail(spec, live_snapshot=None, limit=10)

    assert detail["summary"]["total_alerts"] == 0
    assert detail["summary"]["completed_alerts"] == 0
    assert detail["alerts"] == []
    assert detail["data_error"] == "missing_alert_tables"


def test_infer_primary_repo_root_promotes_worktree_parent() -> None:
    worktree_file = Path('/home/john/eth/.worktrees/exp-ui-v1/dexscreen/strategy_dashboard.py')
    regular_file = Path('/home/john/eth/dexscreen/strategy_dashboard.py')

    assert infer_primary_repo_root(worktree_file) == Path('/home/john/eth')
    assert infer_primary_repo_root(regular_file) == Path('/home/john/eth')


def test_load_process_snapshot_reads_elapsed_from_pid_file(tmp_path: Path, monkeypatch) -> None:
    pid_file = tmp_path / "live_monitor_12h.pid"
    pid_file.write_text("4242\n")

    def fake_run(cmd: list[str], check: bool, capture_output: bool, text: bool):
        assert cmd == ["ps", "-o", "etimes=", "-p", "4242"]
        return subprocess.CompletedProcess(cmd, 0, stdout="321\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    snapshot = load_process_snapshot("monitor", pid_file)

    assert snapshot["name"] == "monitor"
    assert snapshot["pid"] == 4242
    assert snapshot["running"] is True
    assert snapshot["uptime_sec"] == 321


def test_strategy_dashboard_frontend_contains_matrix_and_detail_surface() -> None:
    html = render_strategy_dashboard_index(api_port=39083)

    assert "ETH 策略总控台" in html
    assert 'id="strategyGrid"' in html
    assert 'id="strategyDetail"' in html
    assert 'id="strategyAlertRows"' in html
    assert "真 ACC" in html
    assert "总金狗" in html
    assert "已报警" in html
    assert "实时监控币数" in html
    assert "报警时间" in html
    assert "证据 / 走势" in html
    assert "function renderStrategyGrid(strategies)" in html
    assert "function renderStrategyDetail(detail)" in html
    assert "function renderAlertRows(rows)" in html
