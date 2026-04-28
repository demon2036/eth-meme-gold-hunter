import json
import os
import sqlite3
import subprocess
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dexscreen.live_monitor import (
    _classify_live_gainer_recall_still_open_entry,
    _replay_live_gainer_recall_miss_counterfactual,
)
from dexscreen.output import update_current_strategy_replay_audit as replay_audit
from dexscreen.output.update_current_strategy_replay_audit import (
    DEFAULT_CANDIDATES_PATH,
    DEFAULT_STRICT_CSV_PATH,
    annotate_snapshot_achievers_current_strategy_status,
    build_current_strategy_replay_audit,
)

MODULE_OUTPUT_ROOT = Path(__file__).resolve().parent


def _resolve_runtime_path_env(name: str, default: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default.resolve()
    return Path(raw).expanduser().resolve()


def _resolve_output_path_env(name: str, default: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default.resolve()
    return Path(raw).expanduser().resolve()


ROOT = _resolve_runtime_path_env("DEXSCREEN_RUNTIME_OUTPUT_ROOT", MODULE_OUTPUT_ROOT)
API_URL = str(os.environ.get("DEXSCREEN_LIVE_API_URL") or 'http://127.0.0.1:18083/api/live').strip()
OUTPUT = _resolve_output_path_env("DEXSCREEN_AUDIT_OUTPUT_PATH", MODULE_OUTPUT_ROOT / 'live_goal_completion_audit.json')
LIVE_STATE_PATH = ROOT / 'live_state.json'
OBSERVER_PATH = ROOT / 'live_coverage_observer_12h.jsonl'
DB_PATH = ROOT / 'dexscreen.db'
PACIFIC_TZ = ZoneInfo("America/Los_Angeles")


def load_live_api():
    last_error = None
    for attempt in range(3):
        try:
            return json.load(urllib.request.urlopen(API_URL, timeout=90))
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(10)
    if LIVE_STATE_PATH.exists():
        payload = json.loads(LIVE_STATE_PATH.read_text(encoding='utf-8', errors='replace'))
        if isinstance(payload, dict):
            return payload
    raise last_error


def pid_alive(pid):
    return subprocess.run(['ps', '-p', str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def read_live_pid(path, pattern):
    pid = path.read_text().strip() if path.exists() else ''
    if pid and pid_alive(pid):
        return pid
    try:
        lines = subprocess.check_output(['pgrep', '-af', pattern], text=True).splitlines()
    except subprocess.CalledProcessError:
        return pid
    for line in lines:
        found = line.split()[0]
        if found and pid_alive(found):
            path.write_text(found + '\n', encoding='utf-8')
            return found
    return pid


def _fetchall_or_none(conn: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row] | None:
    try:
        return conn.execute(query, params).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise


def load_observer_records():
    records = []
    if not OBSERVER_PATH.exists():
        return records
    for line in OBSERVER_PATH.read_text(encoding='utf-8', errors='replace').splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if 'strict_outcomes' in item or 'gold_like_unalerted_count' in item:
            records.append(item)
    return records


def load_forward_gold_tokens():
    if not DB_PATH.exists():
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = _fetchall_or_none(conn, '''
    SELECT f.token_address,
           MAX(f.trigger_ts) latest_trigger_ts,
           COUNT(*) gold_rows,
           MAX(o.peak_market_cap_usd) peak_mc,
           MAX(o.gain_pct) max_gain_pct,
           MAX(o.holder_count) max_holders,
           f.payload_json
    FROM forward_audits f
    JOIN forward_audit_outcomes o ON o.action=f.action AND o.pool_address=f.pool_address AND o.trigger_ts=f.trigger_ts
    WHERE o.gold_dog_success=1 OR o.gold_dog_success_6h=1
    GROUP BY f.token_address
    ORDER BY latest_trigger_ts DESC
    ''')
    conn.close()
    if rows is None:
        return []
    result = []
    for row in rows:
        payload = json.loads(row['payload_json'] or '{}')
        result.append({
            'latest_time_utc': datetime.fromtimestamp(row['latest_trigger_ts'], timezone.utc).isoformat(timespec='seconds'),
            'symbol': payload.get('symbol'),
            'token_address': row['token_address'],
            'debot_url': payload.get('debot_url') or f"https://app.debot.ai/token/eth/{row['token_address']}",
            'gold_rows': row['gold_rows'],
            'peak_mc': row['peak_mc'],
            'max_gain_pct': row['max_gain_pct'],
            'max_holders': row['max_holders'],
        })
    return result


def load_gold_hunter_refresher_status(
    *,
    pid_path=ROOT / 'gold_hunter_refresher_12h.pid',
    candidates_path=ROOT / 'gold_hunter' / 'candidates_seen.jsonl',
    log_path=ROOT / 'gold_hunter_refresher_12h.log',
):
    pid = pid_path.read_text().strip() if Path(pid_path).exists() else ''
    latest_candidate_seen_utc = ''
    latest_candidate_symbol = ''
    path = Path(candidates_path)
    if path.exists():
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            seen_utc = str(item.get('seen_utc') or '').strip()
            if seen_utc:
                latest_candidate_seen_utc = seen_utc
                latest_candidate_symbol = str(item.get('symbol') or '')
    return {
        'pid': pid,
        'alive': pid_alive(pid) if pid else False,
        'pid_file': str(pid_path),
        'log_path': str(log_path),
        'candidates_path': str(candidates_path),
        'latest_candidate_seen_utc': latest_candidate_seen_utc,
        'latest_candidate_symbol': latest_candidate_symbol,
    }


def load_strict_recent_alerts(limit=10):
    if not DB_PATH.exists():
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = _fetchall_or_none(
        conn,
        """
        SELECT a.detector, a.token_address, a.pool_address, a.trigger_ts, a.market_cap_usd alert_mc, a.payload_json,
               o.status, o.success, o.peak_market_cap_usd, o.peak_market_cap_ts, o.gain_pct,
               o.holder_count, o.gold_dog_success, o.gold_dog_status,
               o.status_6h, o.success_6h, o.peak_market_cap_usd_6h, o.gain_pct_6h,
               o.gold_dog_success_6h, o.gold_dog_status_6h
        FROM alerts a
        LEFT JOIN alert_outcomes o ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE a.detector='ENTER_100'
        ORDER BY a.trigger_ts DESC
        LIMIT ?
        """,
        (int(limit),),
    )
    conn.close()
    if rows is None:
        return []
    result = []
    for row in rows:
        payload = json.loads(row["payload_json"] or "{}")
        gate_label = strict_gate_label(payload)
        result.append(
            {
                "trigger_time_utc": datetime.fromtimestamp(row["trigger_ts"], timezone.utc).isoformat(timespec="seconds"),
                "symbol": payload.get("symbol"),
                "token_address": row["token_address"],
                "debot_url": f"https://app.debot.ai/token/eth/{row['token_address']}",
                "pool_address": row["pool_address"],
                "alert_mc": row["alert_mc"],
                "m5_change_pct": payload.get("m5_change_pct"),
                "one_minute_diff_pct": payload.get("one_minute_diff_pct"),
                "m5_buys": payload.get("m5_buys"),
                "holder_count": row["holder_count"] or payload.get("holder_count"),
                "status_1h": row["status"],
                "peak_mc_1h": row["peak_market_cap_usd"],
                "gain_pct_1h": row["gain_pct"],
                "gold_status_1h": row["gold_dog_status"],
                "status_6h": row["status_6h"],
                "peak_mc_6h": row["peak_market_cap_usd_6h"],
                "gain_pct_6h": row["gain_pct_6h"],
                "gold_status_6h": row["gold_dog_status_6h"],
                "gate_label": gate_label,
            }
        )
    return result


def strict_gate_label(payload: dict[str, Any] | None) -> str:
    payload = payload if isinstance(payload, dict) else {}
    report_gate = payload.get("report_gate") or {}
    if isinstance(report_gate, dict):
        gate_logic = str(report_gate.get("gate_logic") or "").strip()
        if gate_logic:
            return gate_logic
    source_blind_reason = str(payload.get("source_blind_follow_up_reason") or "").strip()
    if source_blind_reason:
        return source_blind_reason
    if str(payload.get("pre_holder_follow_up_reason") or "").strip():
        return "pre_holder_follow_up_holder_confirmed_still_tradeable"
    report_gate_source = str(payload.get("report_gate_source") or "").strip()
    if report_gate_source:
        return report_gate_source
    return "unknown"


def _strict_outcome_is_completed(status: Any) -> bool:
    text = str(status or "").strip().lower()
    return bool(text) and not text.startswith("pending")


def _strict_trigger_time_bucket(trigger_ts: Any) -> str:
    ts = int(trigger_ts or 0)
    hour = datetime.fromtimestamp(ts, timezone.utc).astimezone(PACIFIC_TZ).hour
    if 0 <= hour <= 5:
        return "00-05"
    if 6 <= hour <= 11:
        return "06-11"
    if 12 <= hour <= 17:
        return "12-17"
    return "18-23"



def refresh_snapshot_replay_annotations(
    *,
    strict_csv_path=DEFAULT_STRICT_CSV_PATH,
    candidates_path=DEFAULT_CANDIDATES_PATH,
    source_db_path=DB_PATH,
):
    try:
        replay_audit = build_current_strategy_replay_audit(
            strict_csv_path=strict_csv_path,
            candidates_path=candidates_path,
            source_db_path=source_db_path,
        )
        annotation = annotate_snapshot_achievers_current_strategy_status(
            source_db_path=source_db_path,
            audit=replay_audit,
        )
    except Exception as exc:
        return {
            'ok': False,
            'updated_rows': 0,
            'strict_snapshot_gold_tokens': 0,
            'current_formal_rescued_tokens': 0,
            'current_unresolved_tokens': 0,
            'error': type(exc).__name__,
            'reason': str(exc),
            'source_db_path': str(source_db_path),
        }
    return {
        'ok': bool(annotation.get('ok')),
        'updated_rows': int(annotation.get('updated_rows') or 0),
        'strict_snapshot_gold_tokens': int(replay_audit.get('strict_snapshot_gold_tokens') or 0),
        'current_formal_rescued_tokens': int(replay_audit.get('current_formal_rescued_tokens') or 0),
        'current_unresolved_tokens': int(replay_audit.get('current_unresolved_tokens') or 0),
        'generated_utc': replay_audit.get('generated_utc'),
        'source_db_path': str(source_db_path),
    }


def load_strict_outcomes_by_gate(*, db_path=DB_PATH):
    db_path = Path(db_path)
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = _fetchall_or_none(
        conn,
        """
        SELECT a.payload_json,
               o.status, o.success, o.gold_dog_success,
               o.status_6h, o.success_6h, o.gold_dog_success_6h
        FROM alerts a
        LEFT JOIN alert_outcomes o ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE a.detector='ENTER_100'
        """
    )
    conn.close()
    if rows is None:
        return {}
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        payload = json.loads(row["payload_json"] or "{}")
        label = strict_gate_label(payload)
        stats = grouped.setdefault(
            label,
            {
                "total_alerts": 0,
                "completed_alerts": 0,
                "hit_alerts": 0,
                "gold_dog_hit_alerts": 0,
                "completed_6h_alerts": 0,
                "hit_6h_alerts": 0,
                "gold_dog_hit_6h_alerts": 0,
                "by_experiment": {},
            },
        )
        experiment_id = str(payload.get("strategy_experiment_id") or "unknown")
        experiment_stats = stats["by_experiment"].setdefault(
            experiment_id,
            {
                "total_alerts": 0,
                "completed_alerts": 0,
                "hit_alerts": 0,
                "gold_dog_hit_alerts": 0,
                "completed_6h_alerts": 0,
                "hit_6h_alerts": 0,
                "gold_dog_hit_6h_alerts": 0,
            },
        )
        stats["total_alerts"] += 1
        experiment_stats["total_alerts"] += 1
        if _strict_outcome_is_completed(row["status"]):
            stats["completed_alerts"] += 1
            experiment_stats["completed_alerts"] += 1
            if bool(row["success"]):
                stats["hit_alerts"] += 1
                experiment_stats["hit_alerts"] += 1
            if bool(row["gold_dog_success"]):
                stats["gold_dog_hit_alerts"] += 1
                experiment_stats["gold_dog_hit_alerts"] += 1
        if _strict_outcome_is_completed(row["status_6h"]):
            stats["completed_6h_alerts"] += 1
            experiment_stats["completed_6h_alerts"] += 1
            if bool(row["success_6h"]):
                stats["hit_6h_alerts"] += 1
                experiment_stats["hit_6h_alerts"] += 1
            if bool(row["gold_dog_success_6h"]):
                stats["gold_dog_hit_6h_alerts"] += 1
                experiment_stats["gold_dog_hit_6h_alerts"] += 1
    return grouped


def load_strict_outcomes_by_experiment(*, db_path=DB_PATH):
    db_path = Path(db_path)
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = _fetchall_or_none(
        conn,
        """
        SELECT a.payload_json,
               o.status, o.success, o.gold_dog_success,
               o.status_6h, o.success_6h, o.gold_dog_success_6h
        FROM alerts a
        LEFT JOIN alert_outcomes o ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
        WHERE a.detector='ENTER_100'
        """
    )
    conn.close()
    if rows is None:
        return {}
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        payload = json.loads(row["payload_json"] or "{}")
        experiment_id = str(payload.get("strategy_experiment_id") or "unknown")
        gate_label = strict_gate_label(payload)
        stats = grouped.setdefault(
            experiment_id,
            {
                "total_alerts": 0,
                "completed_alerts": 0,
                "hit_alerts": 0,
                "gold_dog_hit_alerts": 0,
                "completed_6h_alerts": 0,
                "hit_6h_alerts": 0,
                "gold_dog_hit_6h_alerts": 0,
                "by_gate": {},
            },
        )
        gate_stats = stats["by_gate"].setdefault(
            gate_label,
            {
                "total_alerts": 0,
                "completed_alerts": 0,
                "hit_alerts": 0,
                "gold_dog_hit_alerts": 0,
                "completed_6h_alerts": 0,
                "hit_6h_alerts": 0,
                "gold_dog_hit_6h_alerts": 0,
            },
        )
        stats["total_alerts"] += 1
        gate_stats["total_alerts"] += 1
        if _strict_outcome_is_completed(row["status"]):
            stats["completed_alerts"] += 1
            gate_stats["completed_alerts"] += 1
            if bool(row["success"]):
                stats["hit_alerts"] += 1
                gate_stats["hit_alerts"] += 1
            if bool(row["gold_dog_success"]):
                stats["gold_dog_hit_alerts"] += 1
                gate_stats["gold_dog_hit_alerts"] += 1
        if _strict_outcome_is_completed(row["status_6h"]):
            stats["completed_6h_alerts"] += 1
            gate_stats["completed_6h_alerts"] += 1
            if bool(row["success_6h"]):
                stats["hit_6h_alerts"] += 1
                gate_stats["hit_6h_alerts"] += 1
            if bool(row["gold_dog_success_6h"]):
                stats["gold_dog_hit_6h_alerts"] += 1
                gate_stats["gold_dog_hit_6h_alerts"] += 1
    return grouped


def load_strict_outcomes_by_trigger_time_bucket(*, db_path=DB_PATH):
    db_path = Path(db_path)
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT a.trigger_ts,
                   o.status, o.success, o.gold_dog_success,
                   o.status_6h, o.success_6h, o.gold_dog_success_6h
            FROM alerts a
            LEFT JOIN alert_outcomes o ON o.detector=a.detector AND o.pool_address=a.pool_address AND o.trigger_ts=a.trigger_ts
            WHERE a.detector='ENTER_100'
            """
        ).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return {}
    conn.close()
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        label = _strict_trigger_time_bucket(row["trigger_ts"])
        stats = grouped.setdefault(
            label,
            {
                "total_alerts": 0,
                "completed_alerts": 0,
                "hit_alerts": 0,
                "gold_dog_hit_alerts": 0,
                "completed_6h_alerts": 0,
                "hit_6h_alerts": 0,
                "gold_dog_hit_6h_alerts": 0,
            },
        )
        stats["total_alerts"] += 1
        if _strict_outcome_is_completed(row["status"]):
            stats["completed_alerts"] += 1
            if bool(row["success"]):
                stats["hit_alerts"] += 1
            if bool(row["gold_dog_success"]):
                stats["gold_dog_hit_alerts"] += 1
        if _strict_outcome_is_completed(row["status_6h"]):
            stats["completed_6h_alerts"] += 1
            if bool(row["success_6h"]):
                stats["hit_6h_alerts"] += 1
            if bool(row["gold_dog_success_6h"]):
                stats["gold_dog_hit_6h_alerts"] += 1
    for stats in grouped.values():
        completed = int(stats["completed_alerts"] or 0)
        completed_6h = int(stats["completed_6h_alerts"] or 0)
        stats["hit_rate_pct"] = round(100.0 * int(stats["hit_alerts"] or 0) / completed, 2) if completed else 0.0
        stats["gold_dog_hit_rate_pct"] = round(100.0 * int(stats["gold_dog_hit_alerts"] or 0) / completed, 2) if completed else 0.0
        stats["hit_6h_rate_pct"] = round(100.0 * int(stats["hit_6h_alerts"] or 0) / completed_6h, 2) if completed_6h else 0.0
        stats["gold_dog_hit_6h_rate_pct"] = round(100.0 * int(stats["gold_dog_hit_6h_alerts"] or 0) / completed_6h, 2) if completed_6h else 0.0
    return grouped


def _late_gold_watch_classification_counts(rows):
    counts = Counter()
    for row in rows or []:
        key = str(row.get('classification') or 'unknown')
        counts[key] += 1
    return dict(counts)


def build_late_gold_watch_counterfactual_summary(
    late_gold_watch_classification,
    *,
    candidates_path=DEFAULT_CANDIDATES_PATH,
    source_db_path=DB_PATH,
    current_ts=None,
):
    replay_rows = [
        row for row in (late_gold_watch_classification or [])
        if str(row.get('token_address') or '').strip()
    ]
    base = {
        'total': len(replay_rows),
        'rescued_count': 0,
        'still_open_count': 0,
        'still_open_actionable_count': 0,
        'rescued': [],
        'still_open': [],
        'by_token': {},
    }
    if not replay_rows:
        return {'ok': True, **base}

    candidates_path = Path(candidates_path)
    source_db = Path(source_db_path)
    if not candidates_path.is_file():
        return {'ok': False, 'error': f'missing_candidates_history:{candidates_path}', **base}
    if not source_db.is_file():
        return {'ok': False, 'error': f'missing_source_db:{source_db}', **base}

    replay_ts = int(current_ts or time.time())
    strict_records = [
        {'token_address': str(row.get('token_address') or ''), 'hit_ts': replay_ts}
        for row in replay_rows
    ]
    try:
        histories = replay_audit.load_candidate_histories(
            candidates_path=candidates_path,
            strict_records=strict_records,
        )
        entries = []
        for row in replay_rows:
            token = replay_audit._address(row.get('token_address'))
            replayed = _replay_live_gainer_recall_miss_counterfactual(
                {
                    'symbol': row.get('symbol'),
                    'token_address': token,
                    'pair_address': row.get('pair_address') or '',
                    'debot_url': row.get('debot_url') or f'https://app.debot.ai/token/eth/{token}',
                    'status': 'late_gold_watch_current',
                },
                history_rows=histories.get(token, []),
                source_db_path=source_db,
                current_ts=replay_ts,
            )
            if replayed.get('rescued'):
                entries.append({**row, **replayed, 'counterfactual_state': 'rescued'})
            else:
                classified = _classify_live_gainer_recall_still_open_entry(
                    replayed,
                    source_db_path=source_db,
                    current_ts=replay_ts,
                )
                entries.append({**row, **classified, 'counterfactual_state': 'still_open'})
    except Exception as exc:
        return {'ok': False, 'error': str(exc), **base}

    rescued = [row for row in entries if row.get('counterfactual_state') == 'rescued']
    still_open = [row for row in entries if row.get('counterfactual_state') == 'still_open']
    actionable_still_open = [row for row in still_open if bool(row.get('actionable', True))]
    by_token = {
        str(row.get('token_address') or '').strip().lower(): row
        for row in entries
        if str(row.get('token_address') or '').strip()
    }
    return {
        'ok': True,
        **base,
        'rescued_count': len(rescued),
        'still_open_count': len(still_open),
        'still_open_actionable_count': len(actionable_still_open),
        'rescued': rescued,
        'still_open': still_open,
        'by_token': by_token,
    }


def build_late_gold_watch_completion_item(
    late_gold_watch,
    *,
    latest_observer_count=None,
    late_gold_watch_classification=None,
    late_gold_watch_counterfactual=None,
    counterfactual_summary=None,
):
    count = len(late_gold_watch or [])
    classification_counts = _late_gold_watch_classification_counts(late_gold_watch_classification or [])
    if late_gold_watch_counterfactual is not None:
        still_open_rows = (late_gold_watch_counterfactual or {}).get('still_open') or []
    else:
        still_open_rows = (counterfactual_summary or {}).get('still_open') or []
    actionable_still_open_tokens = {
        str(row.get('token_address') or '').strip().lower()
        for row in still_open_rows
        if bool(row.get('actionable', True)) and str(row.get('token_address') or '').strip()
    }
    still_open_actionable_late = [
        row for row in (late_gold_watch_classification or [])
        if str(row.get('token_address') or '').strip().lower() in actionable_still_open_tokens
    ]
    if still_open_actionable_late:
        status = 'active_tripwire'
        names = ', '.join(str(row.get('symbol') or row.get('token_address')) for row in still_open_actionable_late[:5])
        gap = f'Current still-open actionable late-gold samples exist: {names}; root-cause and fix before completion'
    elif count and classification_counts.get('missed_pre100_window', 0) > 0:
        status = 'monitoring_recurrence'
        gap = 'Late-gold queue exists, but current actionable pre-threshold shapes appear historical/rescued; keep monitoring recurrence'
    elif count:
        status = 'monitoring_source_late'
        gap = 'Late-gold queue exists, but current samples are dominated by source/context-late conditions; keep monitoring source/context-late recurrence'
    else:
        status = 'clear_currently'
        gap = 'No current late-gold severe miss sample; continue rolling observation'
    return {
        'requirement': 'Detect holder>100 candidates that already reached 100k MC or 100%+ without ENTER_100',
        'status': status,
        'evidence': {
            'api_late_gold_watch_count': count,
            'latest_observer_late_gold_watch_count': latest_observer_count,
            'late_gold_watch_classification_counts': classification_counts,
            'still_open_actionable_late_count': len(still_open_actionable_late),
            'still_open_actionable_late_samples': [
                {
                    'symbol': row.get('symbol'),
                    'token_address': row.get('token_address'),
                    'classification': row.get('classification'),
                    'best_pre100_live_context_market_cap_usd': row.get('best_pre100_live_context_market_cap_usd'),
                    'best_pre100_live_context_holder_count': row.get('best_pre100_live_context_holder_count'),
                }
                for row in still_open_actionable_late[:10]
            ],
        },
        'gap': gap,
    }


def build_strict_accuracy_completion_item(strict):
    strict = strict or {}
    completed = int(strict.get('completed_alerts') or 0)
    evidence = {
        'accuracy_status': strict.get('accuracy_status'),
        'total_alerts': int(strict.get('total_alerts') or 0),
        'completed_alerts': completed,
        'pending_alerts': int(strict.get('pending_alerts') or 0),
        'hit_alerts': int(strict.get('hit_alerts') or 0),
        'hit_rate_pct': float(strict.get('hit_rate_pct') or 0.0),
        'gold_dog_hit_alerts': int(strict.get('gold_dog_hit_alerts') or 0),
        'gold_dog_hit_rate_pct': float(strict.get('gold_dog_hit_rate_pct') or 0.0),
    }
    if completed <= 0:
        status = 'incomplete'
        gap = 'No completed strict ENTER_100 outcomes yet; continue live observation'
    else:
        status = 'in_progress'
        gap = 'Current strict gold-dog hit rate is below the real-time prediction objective; continue tuning from live misses'
    return {
        'requirement': 'Measure strict ENTER_100 accuracy from real alerts only',
        'status': status,
        'evidence': evidence,
        'gap': gap,
    }


def _parse_iso_utc(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None


def build_continuous_runtime_completion_item(
    *,
    first_observed_at_utc=None,
    latest_observed_at_utc=None,
    enhanced_observer_records=0,
):
    first_dt = _parse_iso_utc(first_observed_at_utc)
    latest_dt = _parse_iso_utc(latest_observed_at_utc)
    runtime_hours = 0.0
    if first_dt is not None and latest_dt is not None and latest_dt >= first_dt:
        runtime_hours = round((latest_dt - first_dt).total_seconds() / 3600.0, 2)
    evidence = {
        'observer_first_observed_at_utc': first_observed_at_utc,
        'observer_latest_observed_at_utc': latest_observed_at_utc,
        'enhanced_observer_records': int(enhanced_observer_records or 0),
        'runtime_hours': runtime_hours,
    }
    if runtime_hours >= 12.0:
        status = 'complete'
        gap = ''
    else:
        status = 'incomplete'
        gap = 'Enhanced observer has not yet accumulated 12h of records'
    return {
        'requirement': 'Run continuously for more than 12h',
        'status': status,
        'evidence': evidence,
        'gap': gap,
    }


def _snapshot_max_change(row):
    return max(
        float(row['price_change_m5_pct'] or 0.0),
        float(row['price_change_h1_pct'] or 0.0),
        float(row['price_change_h6_pct'] or 0.0),
    )


def _snapshot_time(row):
    return datetime.fromtimestamp(int(row['ts']), timezone.utc).isoformat(timespec='seconds')


def _safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _safe_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _load_json_object(raw_value):
    if isinstance(raw_value, dict):
        return dict(raw_value)
    if raw_value in (None, ''):
        return {}
    try:
        payload = json.loads(raw_value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _snapshot_has_usable_live_context(row):
    if _safe_int(row['holder_count']) <= 100:
        return False
    raw = _load_json_object(row['raw_json'])
    return str(raw.get('source') or '').strip() == 'live_board'


def _snapshot_source(row):
    raw = _load_json_object(row['raw_json'])
    return str(raw.get('source') or '').strip()


def _candidate_row_json(row):
    return _load_json_object(row['raw_json'])


def _candidate_row_holder_count(row):
    raw = _candidate_row_json(row)
    return _safe_int(raw.get('holder_count'))


def _candidate_row_string_list(row, key):
    raw = _candidate_row_json(row)
    value = raw.get(key)
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _candidate_row_text(row, key):
    raw = _candidate_row_json(row)
    return str(raw.get(key) or '').strip()


def _candidate_time(row):
    return datetime.fromtimestamp(int(row['seen_ts']), timezone.utc).isoformat(timespec='seconds')


def classify_late_gold_watch_rows(late_gold_watch, *, db_path=DB_PATH):
    if not late_gold_watch or not Path(db_path).exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    result = []
    for item in late_gold_watch:
        token = str(item.get('token_address') or '').strip().lower()
        rows = _fetchall_or_none(
            conn,
            '''
            SELECT ts, market_cap_usd, price_change_m5_pct, price_change_h1_pct, price_change_h6_pct, tx_buys_m5, holder_count, raw_json
            FROM snapshots
            WHERE lower(token_address)=?
            ORDER BY ts ASC, market_cap_usd ASC
            ''',
            (token,),
        )
        candidate_rows = _fetchall_or_none(
            conn,
            '''
            SELECT seen_ts, market_cap_usd, decision, no_alert_reason, raw_json
            FROM candidates_seen
            WHERE lower(token_address)=?
            ORDER BY seen_ts ASC
            ''',
            (token,),
        )
        rows = rows or []
        candidate_rows = candidate_rows or []
        entry = {
            'symbol': item.get('symbol'),
            'token_address': token,
            'debot_url': item.get('debot_url'),
            'classification': 'no_snapshot_history',
            'first_seen_utc': None,
            'first_market_cap_usd': None,
            'first_max_change_pct': None,
            'first_seen_source': None,
            'first_100pct_seen_utc': None,
            'first_100pct_market_cap_usd': None,
            'first_100k_seen_utc': None,
            'first_100k_market_cap_usd': None,
            'best_pre100_market_cap_usd': None,
            'best_pre100_seen_utc': None,
            'best_pre100_max_change_pct': None,
            'best_pre100_m5_buys': None,
            'best_pre100_source': None,
            'best_pre100_live_context_market_cap_usd': None,
            'best_pre100_live_context_seen_utc': None,
            'best_pre100_live_context_holder_count': None,
            'best_pre100_live_context_source': None,
            'pre100_live_context_count': 0,
            'pre100_candidate_context_count': 0,
            'first_candidate_seen_utc': None,
            'first_candidate_market_cap_usd': None,
            'first_candidate_holder_count': None,
            'first_candidate_source_tags': [],
            'first_candidate_primary_source': None,
            'first_candidate_latest_event_type': None,
            'first_candidate_forward_audit_action': None,
            'first_candidate_decision': None,
            'first_candidate_no_alert_reason': None,
            'first_candidate_report_gate_hits': [],
            'first_candidate_report_gate_source': None,
            'max_snapshot_market_cap_usd': None,
        }
        if not rows:
            result.append(entry)
            continue
        analysis_rows = list(rows)
        if candidate_rows:
            first_candidate_ts = _safe_int(candidate_rows[0]['seen_ts'])
            rows_before_candidate = [row for row in rows if _safe_int(row['ts']) < first_candidate_ts]
            trailing_pre100_block = []
            collecting = False
            for row in reversed(rows_before_candidate):
                market_cap = _safe_float(row['market_cap_usd'])
                if not collecting:
                    if market_cap >= 100_000.0:
                        continue
                    collecting = True
                    trailing_pre100_block.append(row)
                    continue
                if market_cap < 100_000.0:
                    trailing_pre100_block.append(row)
                    continue
                break
            if trailing_pre100_block:
                anchor_ts = _safe_int(trailing_pre100_block[-1]['ts'])
                anchored_rows = [row for row in rows if _safe_int(row['ts']) >= anchor_ts]
                if anchored_rows:
                    analysis_rows = anchored_rows
        first = analysis_rows[0]
        first_max_change = _snapshot_max_change(first)
        first_100pct = next((row for row in analysis_rows if _snapshot_max_change(row) >= 100.0), None)
        first_100k = next((row for row in analysis_rows if float(row['market_cap_usd'] or 0.0) >= 100_000.0), None)
        first_threshold_ts = min(
            [int(row['ts']) for row in (first_100pct, first_100k) if row is not None],
            default=None,
        )
        pre100_rows = [
            row for row in analysis_rows
            if float(row['market_cap_usd'] or 0.0) < 100_000.0 and _snapshot_max_change(row) < 100.0
            and (first_threshold_ts is None or int(row['ts']) < first_threshold_ts)
        ]
        best_pre100 = max(pre100_rows, key=lambda row: float(row['market_cap_usd'] or 0.0)) if pre100_rows else None
        live_snapshot_rows = [row for row in pre100_rows if _snapshot_has_usable_live_context(row)]
        candidate_pre100_rows = [
            row for row in candidate_rows
            if _safe_float(row['market_cap_usd']) < 100_000.0
            and _candidate_row_holder_count(row) > 100
            and (first_threshold_ts is None or _safe_int(row['seen_ts']) < first_threshold_ts)
        ]
        live_context_rows = [
            {
                'market_cap_usd': _safe_float(row['market_cap_usd']),
                'ts': int(row['ts']),
                'holder_count': _safe_int(row['holder_count']),
                'source': _load_json_object(row['raw_json']).get('source') or 'live_board',
            }
            for row in live_snapshot_rows
        ] + [
            {
                'market_cap_usd': _safe_float(row['market_cap_usd']),
                'ts': int(row['seen_ts']),
                'holder_count': _candidate_row_holder_count(row),
                'source': 'candidate_sample',
            }
            for row in candidate_pre100_rows
        ]
        best_live_context = max(live_context_rows, key=lambda row: row['market_cap_usd']) if live_context_rows else None
        if float(first['market_cap_usd'] or 0.0) >= 100_000.0:
            classification = 'source_late_first_seen_after_100k'
        elif first_max_change >= 100.0:
            classification = 'first_seen_after_100pct'
        elif best_live_context is not None and (first_100pct is not None or first_100k is not None):
            classification = 'missed_pre100_window'
        elif best_pre100 is not None and (first_100pct is not None or first_100k is not None):
            classification = 'pre100_snapshot_without_live_context'
        elif best_pre100 is not None:
            classification = 'pre100_observed_no_100pct_yet'
        else:
            classification = 'no_pre100_signal'
        entry.update(
            {
                'classification': classification,
                'first_seen_utc': _snapshot_time(first),
                'first_market_cap_usd': float(first['market_cap_usd'] or 0.0),
                'first_max_change_pct': first_max_change,
                'first_seen_source': _snapshot_source(first),
                'pre100_live_context_count': len(live_context_rows),
                'pre100_candidate_context_count': len(candidate_pre100_rows),
                'max_snapshot_market_cap_usd': max(float(row['market_cap_usd'] or 0.0) for row in rows),
            }
        )
        if candidate_rows:
            first_candidate = candidate_rows[0]
            entry.update(
                {
                    'first_candidate_seen_utc': _candidate_time(first_candidate),
                    'first_candidate_market_cap_usd': _safe_float(first_candidate['market_cap_usd']),
                    'first_candidate_holder_count': _candidate_row_holder_count(first_candidate),
                    'first_candidate_source_tags': _candidate_row_string_list(first_candidate, 'source_tags'),
                    'first_candidate_primary_source': _candidate_row_text(first_candidate, 'primary_source') or None,
                    'first_candidate_latest_event_type': _candidate_row_text(first_candidate, 'latest_event_type') or None,
                    'first_candidate_forward_audit_action': _candidate_row_text(first_candidate, 'forward_audit_action') or None,
                    'first_candidate_decision': str(first_candidate['decision'] or '') or None,
                    'first_candidate_no_alert_reason': str(first_candidate['no_alert_reason'] or '') or None,
                    'first_candidate_report_gate_hits': _candidate_row_string_list(first_candidate, 'report_gate_hits'),
                    'first_candidate_report_gate_source': _candidate_row_text(first_candidate, 'report_gate_source') or None,
                }
            )
        if first_100pct is not None:
            entry.update(
                {
                    'first_100pct_seen_utc': _snapshot_time(first_100pct),
                    'first_100pct_market_cap_usd': float(first_100pct['market_cap_usd'] or 0.0),
                }
            )
        if first_100k is not None:
            entry.update(
                {
                    'first_100k_seen_utc': _snapshot_time(first_100k),
                    'first_100k_market_cap_usd': float(first_100k['market_cap_usd'] or 0.0),
                }
            )
        if best_pre100 is not None:
            entry.update(
                {
                    'best_pre100_market_cap_usd': float(best_pre100['market_cap_usd'] or 0.0),
                    'best_pre100_seen_utc': _snapshot_time(best_pre100),
                    'best_pre100_max_change_pct': _snapshot_max_change(best_pre100),
                    'best_pre100_m5_buys': int(best_pre100['tx_buys_m5'] or 0),
                    'best_pre100_source': _snapshot_source(best_pre100) or None,
                }
            )
        if best_live_context is not None:
            entry.update(
                {
                    'best_pre100_live_context_market_cap_usd': _safe_float(best_live_context['market_cap_usd']),
                    'best_pre100_live_context_seen_utc': datetime.fromtimestamp(
                        int(best_live_context['ts']), timezone.utc
                    ).isoformat(timespec='seconds'),
                    'best_pre100_live_context_holder_count': _safe_int(best_live_context['holder_count']),
                    'best_pre100_live_context_source': str(best_live_context['source'] or ''),
                }
            )
        result.append(entry)
    conn.close()
    return result


def build_strategy_fix_completion_item(
    forward_gold_tokens,
    late_gold_watch_classification,
    *,
    late_gold_watch_counterfactual=None,
    counterfactual_summary=None,
):
    if late_gold_watch_counterfactual is not None:
        by_token = (late_gold_watch_counterfactual or {}).get('by_token') or {}
        fixed_tokens = {
            str(token or '').strip().lower()
            for token, row in by_token.items()
            if str((row or {}).get('counterfactual_state') or '') == 'rescued'
        }
        still_open_tokens = {
            str(token or '').strip().lower()
            for token, row in by_token.items()
            if str((row or {}).get('counterfactual_state') or '') == 'still_open'
        }
    else:
        fixed_tokens = {
            str(row.get('token_address') or '').strip().lower()
            for row in ((counterfactual_summary or {}).get('counterfactual_fixed') or [])
            if str(row.get('token_address') or '').strip()
        }
        still_open_tokens = {
            str(row.get('token_address') or '').strip().lower()
            for row in ((counterfactual_summary or {}).get('still_open') or [])
            if str(row.get('token_address') or '').strip()
        }
    missed = []
    for row in (late_gold_watch_classification or []):
        if row.get('classification') != 'missed_pre100_window':
            continue
        token = str(row.get('token_address') or '').strip().lower()
        counterfactual_state = 'unmapped'
        if token in still_open_tokens:
            counterfactual_state = 'still_open'
        elif token in fixed_tokens:
            counterfactual_state = 'rescued'
        missed.append(
            {
                'symbol': row.get('symbol'),
                'token_address': row.get('token_address'),
                'debot_url': row.get('debot_url') or f"https://app.debot.ai/token/eth/{row.get('token_address')}",
                'best_pre100_seen_utc': row.get('best_pre100_live_context_seen_utc') or row.get('best_pre100_seen_utc'),
                'best_pre100_market_cap_usd': row.get('best_pre100_live_context_market_cap_usd') or row.get('best_pre100_market_cap_usd'),
                'best_pre100_holder_count': row.get('best_pre100_live_context_holder_count'),
                'best_pre100_context_source': row.get('best_pre100_live_context_source'),
                'first_100pct_seen_utc': row.get('first_100pct_seen_utc'),
                'first_100k_seen_utc': row.get('first_100k_seen_utc'),
                'counterfactual_state': counterfactual_state,
            }
        )
    still_open_missed = [row for row in missed if row.get('counterfactual_state') == 'still_open']
    rescued_missed = [row for row in missed if row.get('counterfactual_state') == 'rescued']
    unmapped_missed = [row for row in missed if row.get('counterfactual_state') == 'unmapped']
    evidence = {
        'forward_gold_distinct_tokens': forward_gold_tokens,
        'missed_pre100_window_count': len(missed),
        'missed_pre100_windows': missed[:10],
        'still_open_missed_pre100_window_count': len(still_open_missed),
        'still_open_missed_pre100_windows': still_open_missed[:10],
        'rescued_missed_pre100_window_count': len(rescued_missed),
        'rescued_missed_pre100_windows': rescued_missed[:10],
        'unmapped_missed_pre100_window_count': len(unmapped_missed),
    }
    if still_open_missed:
        names = ', '.join(str(row.get('symbol') or row.get('token_address')) for row in still_open_missed[:5])
        gap = (
            f"Current still-open missed_pre100_window live samples found: {names}; "
            "verify current rules cover this shape and continue watching for post-fix recurrence"
        )
        status = 'in_progress'
    elif missed:
        names = ', '.join(str(row.get('symbol') or row.get('token_address')) for row in missed[:5])
        gap = (
            f"Historical missed_pre100_window shapes observed: {names}; "
            "current counterfactual replay does not show a still-open actionable sample, so keep monitoring recurrence"
        )
        status = 'monitoring_recurrence'
    else:
        gap = 'No actionable missed_pre100_window sample in current late-gold classification; wait for next live sample'
        status = 'waiting_for_next_sample'
    return {
        'requirement': 'Fix strategy when real live miss is observed',
        'status': status,
        'evidence': evidence,
        'gap': gap,
    }


def main():
    snapshot_replay_annotation = refresh_snapshot_replay_annotations()
    api = load_live_api()
    board = api.get('board') or []
    observer_records = load_observer_records()
    latest_observer = observer_records[-1] if observer_records else {}
    first_observer = observer_records[0] if observer_records else {}
    forward_gold_tokens = load_forward_gold_tokens()
    gold_hunter_refresher = load_gold_hunter_refresher_status()
    strict_recent_alerts = load_strict_recent_alerts()
    strict_outcomes_by_gate = load_strict_outcomes_by_gate()
    strict_outcomes_by_experiment = load_strict_outcomes_by_experiment()
    strict_outcomes_by_trigger_time_bucket = load_strict_outcomes_by_trigger_time_bucket()
    monitor_pid = read_live_pid(ROOT / 'live_monitor_12h.pid', 'dexscreen.live_monitor')
    observer_pid = read_live_pid(ROOT / 'live_coverage_observer_12h.pid', 'live_coverage_observer_12h.py')
    refresher_pid_path = ROOT / 'live_goal_audit_refresher_12h.pid'
    refresher_pid = refresher_pid_path.read_text().strip() if refresher_pid_path.exists() else ''
    strict = api.get('strict_outcomes') or {}
    tripwire = api.get('gold_like_unalerted') or []
    late_gold_watch = api.get('late_gold_watch') or []
    late_gold_watch_classification = classify_late_gold_watch_rows(late_gold_watch)
    late_gold_watch_counterfactual = build_late_gold_watch_counterfactual_summary(
        late_gold_watch_classification,
        current_ts=int(api.get('last_refresh_at') or time.time()),
    )
    completion_items = [
        {
            'requirement': 'Use real live data, not mock/backtest, for prediction loop',
            'status': 'in_progress',
            'evidence': ['live API queried', 'observer JSONL appending', 'SQLite forward outcomes queried'],
            'gap': 'Needs continued runtime observation; no final 12h+ audit yet',
        },
        {
            **build_continuous_runtime_completion_item(
                first_observed_at_utc=first_observer.get('observed_at_utc'),
                latest_observed_at_utc=latest_observer.get('observed_at_utc'),
                enhanced_observer_records=len(observer_records),
            ),
        },
        {
            'requirement': 'Detect m5>=120 holder>100 candidates that did not alert',
            'status': 'active_tripwire',
            'evidence': {
                'api_gold_like_unalerted_count': len(tripwire),
                'latest_observer_gold_like_unalerted_count': latest_observer.get('gold_like_unalerted_count'),
            },
            'gap': 'No current gold-like unalerted sample to tune against',
        },
        build_late_gold_watch_completion_item(
            late_gold_watch,
            latest_observer_count=latest_observer.get('late_gold_watch_count'),
            late_gold_watch_classification=late_gold_watch_classification,
            late_gold_watch_counterfactual=late_gold_watch_counterfactual,
            counterfactual_summary=api.get('live_gainer_recall_counterfactual') or {},
        ),
        build_strict_accuracy_completion_item(strict),
        build_strategy_fix_completion_item(
            forward_gold_tokens,
            late_gold_watch_classification,
            late_gold_watch_counterfactual=late_gold_watch_counterfactual,
            counterfactual_summary=api.get('live_gainer_recall_counterfactual') or {},
        ),
    ]
    audit = {
        'generated_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'goal_status': 'active_not_complete',
        'monitor': {
            'pid': monitor_pid,
            'alive': pid_alive(monitor_pid),
            'runtime_status': api.get('runtime_status'),
            'last_error': api.get('last_error'),
            'scan_interval_sec': api.get('scan_interval_sec'),
            'board_count': len(board),
        },
        'observer': {
            'pid': observer_pid,
            'alive': pid_alive(observer_pid),
            'path': str(OBSERVER_PATH),
            'enhanced_record_count': len(observer_records),
            'first_observed_at_utc': first_observer.get('observed_at_utc'),
            'latest_observed_at_utc': latest_observer.get('observed_at_utc'),
        },
        'gold_hunter_refresher': gold_hunter_refresher,
        'audit_refresher': {
            'pid': refresher_pid,
            'alive': pid_alive(refresher_pid) if refresher_pid else False,
            'interval_sec': 300,
            'log_path': str(ROOT / 'live_goal_audit_refresher_12h.log'),
        },
        'live_tripwires': {
            'enter100_count': sum(1 for row in board if row.get('alert_action') == 'ENTER_100'),
            'gold_like_unalerted': tripwire,
            'late_gold_watch': late_gold_watch,
            'late_gold_watch_classification': late_gold_watch_classification,
            'late_gold_watch_counterfactual': late_gold_watch_counterfactual,
            'coverage_alerts': api.get('coverage_alerts') or [],
        },
        'strict_outcomes': strict,
        'strict_outcomes_by_gate': strict_outcomes_by_gate,
        'strict_outcomes_by_experiment': strict_outcomes_by_experiment,
        'strict_outcomes_by_trigger_time_bucket': strict_outcomes_by_trigger_time_bucket,
        'strict_recent_alerts': strict_recent_alerts,
        'snapshot_replay_annotation': snapshot_replay_annotation,
        'forward_gold_distinct_tokens': forward_gold_tokens,
        'completion_items': completion_items,
        'completion_decision': 'not_complete',
        'completion_blockers': [item['gap'] for item in completion_items if item['status'] != 'complete'],
    }
    OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'wrote': str(OUTPUT),
        'generated_at_utc': audit['generated_at_utc'],
        'completion_decision': audit['completion_decision'],
        'monitor_alive': audit['monitor']['alive'],
        'observer_alive': audit['observer']['alive'],
        'audit_refresher_alive': audit['audit_refresher']['alive'],
        'gold_like_unalerted_count': len(tripwire),
        'late_gold_watch_count': len(late_gold_watch),
        'strict_accuracy_status': strict.get('accuracy_status'),
        'snapshot_replay_annotation_ok': snapshot_replay_annotation.get('ok'),
        'snapshot_replay_annotation_updated_rows': snapshot_replay_annotation.get('updated_rows'),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
