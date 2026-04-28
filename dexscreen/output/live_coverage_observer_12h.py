import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MODULE_OUTPUT_ROOT = Path(__file__).resolve().parent


def _resolve_runtime_output_root() -> Path:
    raw = str(os.environ.get("DEXSCREEN_RUNTIME_OUTPUT_ROOT") or "").strip()
    if not raw:
        return MODULE_OUTPUT_ROOT
    return Path(raw).expanduser().resolve()


def _resolve_output_path() -> Path:
    raw = str(os.environ.get("DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return _resolve_runtime_output_root() / "live_coverage_observer_12h.jsonl"


OUT = _resolve_output_path()
URL = str(os.environ.get("DEXSCREEN_LIVE_API_URL") or "http://127.0.0.1:18083/api/live").strip()
END = time.time() + int(os.environ.get("DEXSCREEN_OBSERVER_DURATION_SEC", str(12 * 3600)))
LIVE_GAINER_RECALL_MIN_REFERENCE_MC = float(os.environ.get('DEXSCREEN_LIVE_GAINER_RECALL_MIN_REFERENCE_MC', '100000'))

def parse_ts(value):
    if value in (None, ""):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        pass
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0

def parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0

def parse_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0

def utc_from_ts(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat() if ts else ""

def resolve_observer_started_at_ts():
    env_ts = parse_ts(os.environ.get("DEXSCREEN_OBSERVER_STARTED_AT_TS"))
    if env_ts > 0:
        return env_ts
    if OUT.exists():
        try:
            for line in OUT.read_text(encoding="utf-8", errors="replace").splitlines():
                item = json.loads(line)
                ts = parse_ts(item.get("observer_started_at_ts") or item.get("observed_at_utc"))
                if ts > 0:
                    return ts
        except Exception:
            pass
    return int(time.time())

OBSERVER_STARTED_AT_TS = resolve_observer_started_at_ts()

def core_stats(payload, key):
    stats = payload.get(key) or {}
    return {name: stats.get(name) for name in (
        'total_alerts', 'completed_alerts', 'pending_alerts', 'hit_alerts', 'hit_rate_pct',
        'gold_dog_hit_alerts', 'gold_dog_hit_rate_pct', 'accuracy_status'
    )}

def compact_row(row):
    report = row.get('report') or {}
    agent_fields = compact_agent_fields(report)
    return {
        'symbol': row.get('symbol'),
        'token_address': row.get('token_address'),
        'debot_url': row.get('debot_url'),
        'alert_action': row.get('alert_action') or '',
        'market_cap_usd': row.get('market_cap_usd'),
        'liquidity_usd': row.get('liquidity_usd'),
        'm5_change_pct': row.get('m5_change_pct'),
        'one_minute_diff_pct': row.get('one_minute_diff_pct'),
        'm5_buys': row.get('m5_buys'),
        'holder_count': row.get('holder_count'),
        'report_gate_source': row.get('report_gate_source'),
        'report_gate_hits': row.get('report_gate_hits') or [],
        'alert_detector': row.get('alert_detector') or '',
        'token_has_enter_100_alert': bool(row.get('token_has_enter_100_alert')),
        'token_enter_100_market_cap_usd': row.get('token_enter_100_market_cap_usd'),
        'forward_audit_action': row.get('forward_audit_action') or '',
        'forward_audit_reason': row.get('forward_audit_reason') or '',
        **agent_fields,
    }

def compact_agent_fields(report):
    return {
        'agent_decision': report.get('agent_decision') or '',
        'agent_narrative_trigger': report.get('agent_narrative_trigger') or '',
        'agent_distribution_path': report.get('agent_distribution_path') or '',
        'agent_trade_action': report.get('agent_trade_action') or '',
        'report_status': report.get('status') or '',
    }

def attach_agent_fields(row, report_by_token):
    token = str(row.get('token_address') or '').lower()
    return {**row, **report_by_token.get(token, {})}

def has_alert_marker(row, marker):
    marker = str(marker or '').strip()
    hits = {str(hit or '').strip() for hit in (row.get('report_gate_hits') or [])}
    return (
        str(row.get('alert_action') or '').strip() == marker
        or str(row.get('alert_detector') or '').strip() == marker
        or str(row.get('report_gate_source') or '').strip() == marker
        or str(row.get('forward_audit_action') or '').strip() == marker
        or marker in hits
    )

def compute_gold_like_unalerted(strong_m5_rows):
    return [
        row for row in strong_m5_rows
        if parse_int(row.get('holder_count')) > 100
        and not row.get('token_has_enter_100_alert')
        and not has_alert_marker(row, 'ENTER_100')
        and not has_alert_marker(row, 'LATE_GOLD_WATCH')
        and not has_alert_marker(row, 'PRE_HOLDER_GOLD_WATCH')
        and not has_alert_marker(row, 'UNKNOWN_HOLDER_GOLD_WATCH')
    ]

def max_change_pct(row):
    return max(
        parse_float(row.get('m5_change_pct')),
        parse_float(row.get('h1_change_pct')),
        parse_float(row.get('h6_change_pct')),
    )

def compute_holder_gt100_max_ge100_unalerted(rows):
    return [
        row for row in rows
        if parse_int(row.get('holder_count')) > 100
        and max_change_pct(row) >= 100
        and not row.get('token_has_enter_100_alert')
        and not has_alert_marker(row, 'ENTER_100')
        and not has_alert_marker(row, 'LATE_GOLD_WATCH')
        and not has_alert_marker(row, 'PRE_HOLDER_GOLD_WATCH')
        and not has_alert_marker(row, 'UNKNOWN_HOLDER_GOLD_WATCH')
    ]

def select_gold_like_unalerted(payload, strong_m5_rows, report_by_token):
    if 'gold_like_unalerted' in payload:
        return [
            attach_agent_fields(row, report_by_token)
            for row in (payload.get('gold_like_unalerted') or [])
        ]
    return compute_gold_like_unalerted(strong_m5_rows)

def compact_recall_row(row):
    return {
        'status': row.get('status'),
        'symbol': row.get('symbol'),
        'token_address': row.get('token_address'),
        'debot_url': row.get('debot_url'),
        'alert_detector': row.get('alert_detector') or '',
        'alert_trigger_utc': row.get('alert_trigger_utc') or '',
        'alert_market_cap_usd': row.get('alert_market_cap_usd'),
        'current_market_cap_usd': row.get('current_market_cap_usd'),
        'reference_market_cap_usd': row.get('reference_market_cap_usd'),
        'peak_market_cap_usd': row.get('peak_market_cap_usd'),
        'alert_to_reference_mc_ratio': row.get('alert_to_reference_mc_ratio'),
        'max_change_pct': row.get('max_change_pct'),
        'holder_count': row.get('holder_count'),
        'first_100pct_ts': row.get('first_100pct_ts') or 0,
        'first_100pct_utc': row.get('first_100pct_utc') or '',
        'first_100pct_market_cap_usd': row.get('first_100pct_market_cap_usd'),
        'first_snapshot_ts': row.get('first_snapshot_ts') or 0,
        'first_snapshot_utc': row.get('first_snapshot_utc') or '',
        'first_snapshot_market_cap_usd': row.get('first_snapshot_market_cap_usd'),
        'first_100k_ts': row.get('first_100k_ts') or 0,
        'first_100k_utc': row.get('first_100k_utc') or '',
        'first_100k_market_cap_usd': row.get('first_100k_market_cap_usd'),
    }

def recall_row_is_since(row, min_first_100_ts):
    if not min_first_100_ts:
        return True
    min_ts = int(min_first_100_ts)
    first_snapshot_ts = parse_ts(row.get('first_snapshot_ts') or row.get('first_snapshot_utc'))
    first_snapshot_mc = parse_float(row.get('first_snapshot_market_cap_usd'))
    if first_snapshot_ts and first_snapshot_ts < min_ts and first_snapshot_mc >= LIVE_GAINER_RECALL_MIN_REFERENCE_MC:
        return False
    first_100k_ts = parse_ts(row.get('first_100k_ts') or row.get('first_100k_utc'))
    first_100k_mc = parse_float(row.get('first_100k_market_cap_usd'))
    if first_100k_ts and first_100k_ts < min_ts and (
        first_100k_mc <= 0 or first_100k_mc >= LIVE_GAINER_RECALL_MIN_REFERENCE_MC
    ):
        return False
    first_100_ts = parse_ts(row.get('first_100pct_ts') or row.get('first_100pct_utc'))
    return first_100_ts <= 0 or first_100_ts >= min_ts

def compact_live_gainer_recall(payload, min_first_100_ts=0):
    recall = payload.get('live_gainer_recall') or {}
    raw_hits = [row for row in (recall.get('hits') or []) if recall_row_is_since(row, min_first_100_ts)]
    raw_misses = [row for row in (recall.get('misses') or []) if recall_row_is_since(row, min_first_100_ts)]
    hits = [compact_recall_row(row) for row in raw_hits]
    misses = [compact_recall_row(row) for row in raw_misses]
    total = len(hits) + len(misses)
    return {
        'metric': recall.get('metric') or 'live_gainer_recall',
        'definition': recall.get('definition') or '',
        'total_candidates': total,
        'hit_count': len(hits),
        'miss_count': len(misses),
        'recall_pct': round((len(hits) / total) * 100.0, 2) if total else 0.0,
        'hits': hits,
        'misses_top': misses[:20],
    }

def compact_counterfactual_row(row):
    return {
        **compact_recall_row(row),
        'raw_status': row.get('raw_status') or row.get('status') or '',
        'bucket': row.get('bucket') or '',
        'first_reason': row.get('first_reason') or '',
        'root_cause': row.get('root_cause') or '',
        'actionable': bool(row.get('actionable', True)),
        'rescue_alert_detector': row.get('rescue_alert_detector') or '',
        'rescue_alert_market_cap_usd': row.get('rescue_alert_market_cap_usd'),
    }

def compact_live_gainer_recall_counterfactual(payload, min_first_100_ts=0):
    recall = payload.get('live_gainer_recall_counterfactual') or {}
    raw_fixed = [row for row in (recall.get('counterfactual_fixed') or []) if recall_row_is_since(row, min_first_100_ts)]
    raw_open = [row for row in (recall.get('still_open') or []) if recall_row_is_since(row, min_first_100_ts)]
    fixed = [compact_counterfactual_row(row) for row in raw_fixed]
    still_open = [compact_counterfactual_row(row) for row in raw_open]
    actionable_open = [row for row in still_open if bool(row.get('actionable', True))]
    unactionable_open = [row for row in still_open if not bool(row.get('actionable', True))]
    by_root_cause = {}
    for row in still_open:
        key = str(row.get('root_cause') or 'unknown')
        by_root_cause[key] = by_root_cause.get(key, 0) + 1
    return {
        'metric': recall.get('metric') or 'live_gainer_recall_counterfactual',
        'definition': recall.get('definition') or '',
        'counterfactual_fixed_count': len(fixed),
        'still_open_count': len(still_open),
        'still_open_actionable_count': len(actionable_open),
        'still_open_unactionable_count': len(unactionable_open),
        'still_open_by_root_cause': by_root_cause,
        'counterfactual_fixed_top': fixed[:20],
        'still_open_top': still_open[:20],
    }

def observe_once():
    event = {'observed_at_utc': datetime.now(timezone.utc).isoformat(), 'ok': False}
    try:
        with urllib.request.urlopen(URL, timeout=120) as response:
            payload = json.loads(response.read().decode('utf-8'))
        board = payload.get('board') or []
        report_by_token = {
            str(row.get('token_address') or '').lower(): compact_agent_fields(row.get('report') or {})
            for row in board
            if row.get('token_address')
        }
        compact_board = [compact_row(row) for row in board]
        strong_m5_rows = [row for row in compact_board if parse_float(row.get('m5_change_pct')) >= 120]
        enter100 = [row for row in compact_board if row.get('alert_action') == 'ENTER_100']
        late_gold_watch = [
            attach_agent_fields(row, report_by_token)
            for row in (payload.get('late_gold_watch') or [])
        ]
        gold_like_unalerted = select_gold_like_unalerted(payload, strong_m5_rows, report_by_token)
        holder_gt100_max_ge100_unalerted = compute_holder_gt100_max_ge100_unalerted(compact_board)
        unknown_holder_watch = [row for row in compact_board if has_alert_marker(row, 'UNKNOWN_HOLDER_GOLD_WATCH')]
        event.update({
            'ok': bool(payload.get('ok')),
            'observer_started_at_ts': OBSERVER_STARTED_AT_TS,
            'observer_started_at_utc': utc_from_ts(OBSERVER_STARTED_AT_TS),
            'runtime_status': payload.get('runtime_status'),
            'last_error': payload.get('last_error'),
            'scan_interval_sec': payload.get('scan_interval_sec'),
            'last_refresh_at': payload.get('last_refresh_at'),
            'next_refresh_at': payload.get('next_refresh_at'),
            'next_refresh_delta_sec': parse_int(payload.get('next_refresh_at')) - parse_int(payload.get('last_refresh_at')),
            'last_source_timings_sec': payload.get('last_source_timings_sec') or {},
            'report_queue': dict(payload.get('report_queue') or payload.get('queue') or {}),
            'adjudication_queue': dict(payload.get('adjudication_queue') or {}),
            'adjudication_summary': dict(payload.get('adjudication_summary') or {}),
            'board_count': len(board),
            'm5_120_count': len(strong_m5_rows),
            'enter100': enter100,
            'enter100_count': len(enter100),
            'coverage_alerts': [
                attach_agent_fields(row, report_by_token)
                for row in (payload.get('coverage_alerts') or [])
            ],
            'strong_m5_rows': strong_m5_rows,
            'gold_like_unalerted': gold_like_unalerted,
            'gold_like_unalerted_count': len(gold_like_unalerted),
            'unalerted_m5_ge_120': gold_like_unalerted,
            'unalerted_m5_ge_120_count': len(gold_like_unalerted),
            'holder_gt100_max_ge100_no_action': holder_gt100_max_ge100_unalerted,
            'holder_gt100_max_ge100_no_action_count': len(holder_gt100_max_ge100_unalerted),
            'unknown_holder_watch': unknown_holder_watch,
            'unknown_holder_watch_count': len(unknown_holder_watch),
            'late_gold_watch': late_gold_watch,
            'late_gold_watch_count': len(late_gold_watch),
            'live_gainer_recall': compact_live_gainer_recall(payload),
            'live_gainer_recall_since_observer_start': compact_live_gainer_recall(
                payload,
                min_first_100_ts=OBSERVER_STARTED_AT_TS,
            ),
            'live_gainer_recall_counterfactual': compact_live_gainer_recall_counterfactual(payload),
            'live_gainer_recall_counterfactual_since_observer_start': compact_live_gainer_recall_counterfactual(
                payload,
                min_first_100_ts=OBSERVER_STARTED_AT_TS,
            ),
            'strict_outcomes': core_stats(payload, 'strict_outcomes'),
            'outcomes': core_stats(payload, 'outcomes'),
            'forward_audits': core_stats(payload, 'forward_audits'),
            'forward_audits_6h': core_stats((payload.get('forward_audits') or {}), 'six_hour'),
        })
    except Exception as exc:
        event['error'] = repr(exc)
    return event

def main():
    while time.time() < END:
        event = observe_once()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + '\n')
        time.sleep(60)

if __name__ == '__main__':
    main()
