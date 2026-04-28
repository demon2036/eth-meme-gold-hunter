import json
import subprocess
from pathlib import Path

import pytest
import requests

from dexscreen.live_monitor import (
    build_live_gainer_recall,
    build_gold_like_unalerted,
    build_late_gold_watch_alerts,
    build_report_prompt,
    enter_100_blockers,
    enter_100_report_gate,
    enrich_board_with_alert_outcomes,
    extract_token_address,
    merge_candidate_rows,
    row_is_formal_alert_eligible,
    row_is_strong_m5_shadow_candidate,
    row_passes_enter_100_gate,
    row_passes_precision_capture_ignition_gate,
    row_passes_precision_ignition_gate,
    report_priority_tuple,
)
from dexscreen.store import DexscreenStore


PROMO_TOKEN = "0x1111111111111111111111111111111111111111"
IGNITION_TOKEN = "0x2222222222222222222222222222222222222222"

def _insert_recall_snapshot(
    store: DexscreenStore,
    *,
    pool: str = "0xpool",
    token: str = "0xtoken",
    ts: int,
    market_cap: float,
    h6_change: float,
    holder_count: int = 150,
) -> None:
    store.insert_snapshot(
        pool_address=pool,
        ts=ts,
        token_address=token,
        symbol="MOON",
        token_name="Moon",
        price_usd=1.0,
        market_cap_usd=market_cap,
        fdv_usd=market_cap,
        liquidity_usd=10_000.0,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=10.0,
        price_change_h1_pct=50.0,
        price_change_h6_pct=h6_change,
        tx_buys_m5=5,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": holder_count},
    )

def _monitor_for_queue_tests():
    from dexscreen.live_monitor import DEFAULT_CONFIG_PATH, LiveMonitor

    return LiveMonitor(
        config_path=DEFAULT_CONFIG_PATH,
        host='127.0.0.1',
        port=18081,
        scan_interval_sec=60,
        report_concurrency=1,
        auto_enqueue_limit=10,
    )

def _queue_row(token: str, *, eligible: bool, dispatch: bool = True) -> dict:
    row = {
        'token_address': token,
        'symbol': token[:6],
        'report_eligible': eligible,
        'alert_eligible': eligible,
        'report_gate_source': 'dex_ignition' if eligible else '',
        'source_tags': ['ignition'] if eligible else ['promo'],
        'has_kol_holders': False,
        'kol_hold_count': 0,
        'kols': 0,
        'smart_wallet_count': 0,
        'report_priority_score': 0,
        'm5_change_pct': 20.0 if eligible else 0.0,
        'm5_buys': 2 if eligible else 0,
        'liquidity_usd': 5_000 if eligible else 0,
        'market_cap_usd': 10_000 if eligible else 0,
        'latest_event_ts_ms': 123,
    }
    if eligible and dispatch:
        row['alert_action'] = 'ENTER_100'
        row['report_gate_hits'] = ['dex_ignition', 'ENTER_100']
    return row

__all__ = [name for name in globals() if not name.startswith('__')]
