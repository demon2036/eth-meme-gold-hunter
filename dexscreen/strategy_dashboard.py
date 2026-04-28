from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from dexscreen.strategy_dashboard_frontend import render_strategy_dashboard_index

def infer_primary_repo_root(file_path: Path) -> Path:
    resolved = Path(file_path).resolve()
    if len(resolved.parents) >= 4 and resolved.parents[2].name == '.worktrees':
        return resolved.parents[3]
    return resolved.parents[1]


REPO_ROOT = infer_primary_repo_root(Path(__file__))


@dataclass(frozen=True)
class StrategySpec:
    id: str
    label: str
    description: str
    port: int
    api_live_url: str
    db_path: Path
    audit_path: Path
    output_root: Path
    strategy_branch: str | None = None
    strategy_experiment_id: str | None = None
    adjudicator_mode: str | None = None
    accent: str = "#78e0d8"


DEFAULT_STRATEGY_SPECS: tuple[StrategySpec, ...] = (
    StrategySpec(
        id="evidence",
        label="Narrative Evidence",
        description="辅助叙事预取 + boundary promote 实验线，目标是在不牺牲 recall 的情况下提纯 formal。",
        port=38083,
        api_live_url="http://127.0.0.1:38083/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-v1",
        strategy_experiment_id="exp/narr-evidence-v1",
        accent="#7a94ff",
    ),
    StrategySpec(
        id="kols_m5",
        label="KOL × Tape Veto",
        description="高 KOL 但 tape 弱时提前 veto formal，专打高社交热度低成交延续误报。",
        port=61083,
        api_live_url="http://127.0.0.1:61083/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-kols-m5-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-kols-m5-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-kols-m5-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-kols-m5-v1",
        strategy_experiment_id="exp.narr_evidence_kols_m5_v1",
        adjudicator_mode="formal_veto_high_kol_low_tape",
        accent="#f3a86f",
    ),
    StrategySpec(
        id="kol1_m5lt35",
        label="KOL1 + Low Tape",
        description="任何 KOL 存在但 m5 带宽不足时直接 veto formal，用更激进方式清掉弱社交低成交误报簇。",
        port=60883,
        api_live_url="http://127.0.0.1:60883/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-kol1-m5lt35-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-kol1-m5lt35-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-kol1-m5lt35-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-kol1-m5lt35-v1",
        strategy_experiment_id="exp.narr_evidence_kol1_m5lt35_v1",
        adjudicator_mode="formal_veto_kol_low_tape",
        accent="#ef8f73",
    ),
    StrategySpec(
        id="time_preholder",
        label="Time + Preholder",
        description="按 PT 时段叠加 pre-holder 结构过滤，尝试在活跃时段压制低质量 follow-up。",
        port=64083,
        api_live_url="http://127.0.0.1:64083/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-time-preholder-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-time-preholder-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-time-preholder-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-time-preholder-v1",
        strategy_experiment_id="exp.narr_evidence_time_preholder_v1",
        adjudicator_mode="fast_prefetch_pt_06_11_preholder_veto",
        accent="#f3d36a",
    ),
    StrategySpec(
        id="time_kols",
        label="Time + KOL Veto",
        description="按 PT 时段叠加 KOL veto，验证时段性社交热度是否稳定拉低 formal ACC。",
        port=65083,
        api_live_url="http://127.0.0.1:65083/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-time-kols-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-time-kols-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-time-kols-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-time-kols-v1",
        strategy_experiment_id="exp.narr_evidence_time_kols_v1",
        adjudicator_mode="fast_prefetch_pt_06_11_kols_veto",
        accent="#c792ff",
    ),
    StrategySpec(
        id="fast_evidence",
        label="Fast Evidence",
        description="更严格地区分真实叙事、trusted CA 传播与 launch-plumbing 假信号，压缩 boundary 误放行。",
        port=61883,
        api_live_url="http://127.0.0.1:61883/api/live",
        db_path=REPO_ROOT / ".worktrees/exp-narr-evidence-fast-evidence-v1/dexscreen/output/dexscreen.db",
        audit_path=REPO_ROOT / ".worktrees/exp-narr-evidence-fast-evidence-v1/dexscreen/output/live_goal_completion_audit.json",
        output_root=REPO_ROOT / ".worktrees/exp-narr-evidence-fast-evidence-v1/dexscreen/output",
        strategy_branch="exp/narr-evidence-fast-evidence-v1",
        strategy_experiment_id="exp.narr_evidence_fast_evidence_v1",
        adjudicator_mode="fast_evidence_v1",
        accent="#6fd0f5",
    ),
)


def iso_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def safe_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0



def safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0



def pct(numerator: int | float, denominator: int | float) -> float:
    if not denominator:
        return 0.0
    return round(100.0 * float(numerator) / float(denominator), 2)



def _strategy_filter_sql(spec: StrategySpec) -> tuple[str, list[Any]]:
    clauses = ["a.detector='ENTER_100'"]
    params: list[Any] = []
    if spec.strategy_experiment_id and spec.strategy_branch:
        clauses.append(
            "(json_extract(a.payload_json,'$.strategy_experiment_id')=? OR json_extract(a.payload_json,'$.strategy_branch')=?)"
        )
        params.extend([spec.strategy_experiment_id, spec.strategy_branch])
    elif spec.strategy_experiment_id:
        clauses.append("json_extract(a.payload_json,'$.strategy_experiment_id')=?")
        params.append(spec.strategy_experiment_id)
    elif spec.strategy_branch:
        clauses.append("json_extract(a.payload_json,'$.strategy_branch')=?")
        params.append(spec.strategy_branch)
    return " AND ".join(clauses), params



def load_process_snapshot(name: str, pid_file: Path) -> dict[str, Any]:
    payload = {
        "name": name,
        "pid": 0,
        "running": False,
        "uptime_sec": None,
        "pid_file": str(pid_file),
    }
    try:
        raw = pid_file.read_text().strip()
        pid = int(raw)
    except (OSError, ValueError):
        return payload
    payload["pid"] = pid
    try:
        result = subprocess.run(
            ["ps", "-o", "etimes=", "-p", str(pid)],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return payload
    if result.returncode != 0:
        return payload
    try:
        elapsed = int((result.stdout or "").strip() or "0")
    except ValueError:
        return payload
    payload["running"] = elapsed >= 0
    payload["uptime_sec"] = elapsed
    return payload



def load_live_snapshot(spec: StrategySpec) -> dict[str, Any] | None:
    try:
        with urlopen(spec.api_live_url, timeout=4.0) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return None



def _query_summary(con: sqlite3.Connection, spec: StrategySpec) -> dict[str, Any]:
    where_sql, params = _strategy_filter_sql(spec)
    row = con.execute(
        f"""
        SELECT
          COUNT(*) AS total_alerts,
          SUM(CASE WHEN o.status IN ('hit_100','miss_100') THEN 1 ELSE 0 END) AS completed_alerts,
          SUM(CASE WHEN o.status NOT IN ('hit_100','miss_100') THEN 1 ELSE 0 END) AS pending_alerts,
          SUM(CASE WHEN o.status='hit_100' THEN 1 ELSE 0 END) AS hit_alerts,
          SUM(CASE WHEN o.status='miss_100' THEN 1 ELSE 0 END) AS miss_alerts,
          SUM(CASE WHEN o.gold_dog_success=1 THEN 1 ELSE 0 END) AS gold_hits,
          SUM(CASE WHEN o.status_6h IN ('hit_100','miss_100') THEN 1 ELSE 0 END) AS completed_alerts_6h,
          SUM(CASE WHEN o.status_6h NOT IN ('hit_100','miss_100') THEN 1 ELSE 0 END) AS pending_alerts_6h,
          SUM(CASE WHEN o.status_6h='hit_100' THEN 1 ELSE 0 END) AS hit_alerts_6h,
          SUM(CASE WHEN o.status_6h='miss_100' THEN 1 ELSE 0 END) AS miss_alerts_6h,
          SUM(CASE WHEN o.gold_dog_success_6h=1 THEN 1 ELSE 0 END) AS gold_hits_6h,
          COUNT(DISTINCT a.token_address) AS distinct_tokens
        FROM alerts a
        LEFT JOIN alert_outcomes o
          ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE {where_sql}
        """,
        params,
    ).fetchone()
    if row is None:
        return {
            "total_alerts": 0,
            "completed_alerts": 0,
            "pending_alerts": 0,
            "gold_hits": 0,
            "true_acc_pct": 0.0,
            "completed_alerts_6h": 0,
            "pending_alerts_6h": 0,
            "gold_hits_6h": 0,
            "true_acc_6h_pct": 0.0,
            "distinct_tokens": 0,
        }
    summary = {key: safe_int(row[key]) for key in row.keys()}
    summary["true_acc_pct"] = pct(summary["gold_hits"], summary["completed_alerts"])
    summary["true_acc_6h_pct"] = pct(summary["gold_hits_6h"], summary["completed_alerts_6h"])
    return summary



def _query_alert_rows(con: sqlite3.Connection, spec: StrategySpec, *, limit: int) -> list[dict[str, Any]]:
    where_sql, params = _strategy_filter_sql(spec)
    rows = con.execute(
        f"""
        SELECT
          a.detector,
          a.pool_address,
          a.token_address,
          a.trigger_ts,
          a.market_cap_usd AS alert_market_cap_usd,
          COALESCE(json_extract(a.payload_json,'$.symbol'), (
            SELECT s.symbol FROM snapshots s WHERE s.pool_address=a.pool_address ORDER BY s.ts DESC LIMIT 1
          )) AS symbol,
          json_extract(a.payload_json,'$.strategy_branch') AS strategy_branch,
          json_extract(a.payload_json,'$.strategy_experiment_id') AS strategy_experiment_id,
          json_extract(a.payload_json,'$.adjudicator_mode') AS adjudicator_mode,
          json_extract(a.payload_json,'$.decision_path') AS decision_path,
          json_extract(a.payload_json,'$.adjudicator_result') AS adjudicator_result,
          json_extract(a.payload_json,'$.candidate_class') AS candidate_class,
          CAST(json_extract(a.payload_json,'$.kols') AS INTEGER) AS kols,
          CAST(json_extract(a.payload_json,'$.holder_count') AS INTEGER) AS holder_count,
          CAST(json_extract(a.payload_json,'$.smart_wallet_count') AS INTEGER) AS smart_wallet_count,
          CAST(json_extract(a.payload_json,'$.m5_change_pct') AS REAL) AS m5_change_pct,
          CAST(json_extract(a.payload_json,'$.one_minute_diff_pct') AS REAL) AS one_minute_diff_pct,
          (
            SELECT s.debot_url FROM snapshots s WHERE s.pool_address=a.pool_address ORDER BY s.ts DESC LIMIT 1
          ) AS debot_url,
          o.status,
          o.success,
          o.peak_market_cap_usd AS peak_market_cap_usd_1h,
          o.peak_market_cap_ts AS peak_market_cap_ts_1h,
          o.gain_pct AS gain_pct_1h,
          o.gold_dog_success AS gold_dog_success_1h,
          o.gold_dog_status AS gold_dog_status_1h,
          o.status_6h,
          o.success_6h,
          o.peak_market_cap_usd_6h,
          o.peak_market_cap_ts_6h,
          o.gain_pct_6h,
          o.gold_dog_success_6h,
          o.gold_dog_status_6h
        FROM alerts a
        LEFT JOIN alert_outcomes o
          ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE {where_sql}
        ORDER BY a.trigger_ts DESC
        LIMIT ?
        """,
        [*params, int(limit)],
    ).fetchall()
    return [
        {
            key: row[key]
            for key in row.keys()
        }
        for row in rows
    ]



def load_strategy_detail(
    spec: StrategySpec,
    *,
    live_snapshot: dict[str, Any] | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    data_error = ""
    summary = {
        "total_alerts": 0,
        "completed_alerts": 0,
        "pending_alerts": 0,
        "hit_alerts": 0,
        "miss_alerts": 0,
        "gold_hits": 0,
        "completed_alerts_6h": 0,
        "pending_alerts_6h": 0,
        "hit_alerts_6h": 0,
        "miss_alerts_6h": 0,
        "gold_hits_6h": 0,
        "true_acc_pct": 0.0,
        "true_acc_6h_pct": 0.0,
        "distinct_tokens": 0,
    }
    alerts: list[dict[str, Any]] = []
    try:
        con = sqlite3.connect(spec.db_path)
        con.row_factory = sqlite3.Row
        try:
            summary = _query_summary(con, spec)
            alerts = _query_alert_rows(con, spec, limit=limit)
        finally:
            con.close()
    except sqlite3.OperationalError:
        data_error = "missing_alert_tables"

    monitor_process = load_process_snapshot("monitor", spec.output_root / "live_monitor_12h.pid")
    observer_process = load_process_snapshot("observer", spec.output_root / "live_coverage_observer_12h.pid")
    audit_process = load_process_snapshot("audit", spec.output_root / "live_goal_audit_refresher_12h.pid")

    runtime = live_snapshot if isinstance(live_snapshot, dict) else {}
    board_rows = runtime.get("board") if isinstance(runtime.get("board"), list) else []
    now_ts = int(datetime.now(UTC).timestamp())
    scan_started_at = safe_int(runtime.get("scan_started_at"))
    uptime_sec = monitor_process.get("uptime_sec")
    if scan_started_at > 0:
        runtime_started_at = scan_started_at
        runtime_uptime_sec = max(0, now_ts - scan_started_at)
    elif isinstance(uptime_sec, int):
        runtime_started_at = max(0, now_ts - uptime_sec)
        runtime_uptime_sec = uptime_sec
    else:
        runtime_started_at = 0
        runtime_uptime_sec = None

    return {
        "strategy": {
            "id": spec.id,
            "label": spec.label,
            "description": spec.description,
            "port": spec.port,
            "api_live_url": spec.api_live_url,
            "strategy_branch": spec.strategy_branch,
            "strategy_experiment_id": spec.strategy_experiment_id,
            "adjudicator_mode": spec.adjudicator_mode,
            "accent": spec.accent,
        },
        "summary": summary,
        "runtime": {
            "status": str(runtime.get("runtime_status") or ("up" if monitor_process.get("running") else "down")),
            "last_refresh_at": safe_int(runtime.get("last_refresh_at")),
            "next_refresh_at": safe_int(runtime.get("next_refresh_at")),
            "scan_interval_sec": safe_int(runtime.get("scan_interval_sec")),
            "last_scan_duration_sec": safe_float(runtime.get("last_scan_duration_sec")),
            "queue": runtime.get("queue") if isinstance(runtime.get("queue"), dict) else {},
            "live_board_count": len(board_rows),
            "started_at": runtime_started_at,
            "uptime_sec": runtime_uptime_sec,
            "processes": [monitor_process, observer_process, audit_process],
        },
        "alerts": alerts,
        "detail_limit": int(limit),
        "generated_at_utc": iso_now(),
        "data_error": data_error,
    }



def load_dashboard_snapshot(specs: list[StrategySpec] | tuple[StrategySpec, ...] = DEFAULT_STRATEGY_SPECS) -> dict[str, Any]:
    strategies: list[dict[str, Any]] = []
    running_count = 0
    for spec in specs:
        live_snapshot = load_live_snapshot(spec)
        detail = load_strategy_detail(spec, live_snapshot=live_snapshot, limit=12)
        if detail["runtime"]["status"] not in {"down", "error"}:
            running_count += 1
        summary = {
            **detail["strategy"],
            **detail["summary"],
            "runtime": detail["runtime"],
            "live_board_count": safe_int(detail["runtime"].get("live_board_count")),
            "recent_symbols": [row.get("symbol") for row in detail["alerts"][:3] if row.get("symbol")],
        }
        strategies.append(summary)
    return {
        "generated_at_utc": iso_now(),
        "running_count": running_count,
        "total_strategies": len(strategies),
        "strategies": strategies,
    }


class StrategyDashboard:
    def __init__(self, specs: list[StrategySpec] | tuple[StrategySpec, ...] = DEFAULT_STRATEGY_SPECS) -> None:
        self.specs = list(specs)
        self._by_id = {spec.id: spec for spec in self.specs}

    def dashboard_snapshot(self) -> dict[str, Any]:
        return load_dashboard_snapshot(self.specs)

    def strategy_detail(self, strategy_id: str, *, limit: int = 250) -> dict[str, Any]:
        spec = self._by_id.get(str(strategy_id or "").strip())
        if spec is None:
            return {"ok": False, "error": "unknown_strategy", "strategy_id": strategy_id}
        live_snapshot = load_live_snapshot(spec)
        detail = load_strategy_detail(spec, live_snapshot=live_snapshot, limit=limit)
        return {"ok": True, **detail}


class StrategyDashboardHandler(BaseHTTPRequestHandler):
    dashboard: StrategyDashboard | None = None

    def _send(self, code: int, body: bytes, *, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), content_type="application/json; charset=utf-8")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        dashboard = self.dashboard
        if dashboard is None:
            self._json(500, {"ok": False, "error": "dashboard_unavailable"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path in {"/", "/index.html"}:
            port = self.server.server_port if hasattr(self.server, "server_port") else 39083
            html = render_strategy_dashboard_index(api_port=int(port))
            self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")
            return
        if path == "/api/dashboard":
            self._json(200, {"ok": True, **dashboard.dashboard_snapshot()})
            return
        if path == "/api/dashboard/strategy":
            strategy_id = (query.get("id") or [""])[0]
            limit = safe_int((query.get("limit") or [250])[0]) or 250
            payload = dashboard.strategy_detail(strategy_id, limit=limit)
            self._json(200 if payload.get("ok") else 404, payload)
            return
        if path == "/api/dashboard/routes":
            self._json(200, {"ok": True, "routes": ["/", "/api/dashboard", "/api/dashboard/strategy?id=<strategy>"]})
            return
        self._json(404, {"ok": False, "error": "not_found", "path": path})

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        print(fmt % args, flush=True)



def run_strategy_dashboard_server(host: str = "127.0.0.1", port: int = 39083) -> None:
    StrategyDashboardHandler.dashboard = StrategyDashboard()
    server = ThreadingHTTPServer((host, int(port)), StrategyDashboardHandler)
    print(f"strategy dashboard listening on http://{host}:{port}", flush=True)
    server.serve_forever()



def main() -> None:
    parser = argparse.ArgumentParser(description="Run multi-strategy live observability dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=39083)
    args = parser.parse_args()
    run_strategy_dashboard_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
