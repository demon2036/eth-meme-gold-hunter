from __future__ import annotations

import argparse
import copy
import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, quote, urlparse
from zoneinfo import ZoneInfo

import requests

from dexscreen.config import DexscreenConfig
from dexscreen.debot import enrich_rows_with_debot_kol, kol_priority_tuple
from dexscreen.eth_board_scanner import BoardRow, fetch_positive_board_rows
from dexscreen.eth_ignition_scan import scan_eth_ignition
from dexscreen.eth_promo_scan import scan_eth_promos
from dexscreen.live_frontend import render_live_index
from dexscreen.live_monitor_enter100_continuation import (
    enter_100_continuation_gate_settings,
    row_passes_enter_100_continuation_gate,
)
from dexscreen.live_monitor_gold_hunter import load_gold_hunter_export
from dexscreen.live_monitor_late_pre100_live_context_follow_up import (
    LATE_PRE100_LIVE_CONTEXT_LOOKBACK_SEC,
    apply_late_pre100_live_context_follow_up_promotion,
)
from dexscreen.live_monitor_narrative_adjudication import (
    ALLOW_FORMAL_DECISION,
    BOUNDARY_FORMAL_CLASS,
    PROMOTE_TO_FORMAL_DECISION,
    PROMOTABLE_NEAR_MISS_CLASS,
    REJECT_DECISION,
    VETO_FORMAL_DECISION,
    apply_preholder_boundary_strict_override,
    classify_narrative_candidate,
    fast_prefetch_decision_for_candidate_class,
    timeout_decision_for_candidate_class,
)
from dexscreen.live_monitor_promotions import (
    FOLLOW_UP_GATE,
    PRE_HOLDER_DETECTOR,
    apply_pre_holder_follow_up_promotion,
    pre_holder_follow_up_gate,
)
from dexscreen.live_monitor_snapshot_gold_follow_up import (
    SNAPSHOT_GOLD_FOLLOW_UP_LOOKBACK_SEC,
    apply_snapshot_gold_follow_up_promotion,
)
from dexscreen.live_monitor_source_blind_follow_up import (
    SOURCE_BLIND_DETECTOR,
    SOURCE_BLIND_FOLLOW_UP_GATE,
    apply_source_blind_follow_up_promotion,
    row_is_source_blind_watch_candidate,
    source_blind_follow_up_gate,
    source_blind_watch_reason,
)
from dexscreen.live_monitor_sources import run_timed_source_fetches
from dexscreen.runner import poll_movers_once
from dexscreen.store import DexscreenStore


PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
OUTPUT_ROOT = PACKAGE_ROOT / "output"
REPORT_ROOT = Path(os.environ.get("DEXSCREEN_REPORT_ROOT", "/home/john/eth/data/promo_report_runs")).expanduser()
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "config.example.json"
DEFAULT_SCAN_INTERVAL_SEC = 20
DEFAULT_REPORT_CONCURRENCY = 5
DEFAULT_ADJUDICATION_CONCURRENCY = max(1, int(os.environ.get("DEXSCREEN_ADJUDICATION_CONCURRENCY", "1")))
DEFAULT_AUTO_ENQUEUE_LIMIT = 24
DEFAULT_REPORT_TIMEOUT_SEC = int(os.environ.get("DEXSCREEN_REPORT_TIMEOUT_SEC", "720"))
DEFAULT_REPORT_MODEL_PROVIDER = os.environ.get("DEXSCREEN_REPORT_MODEL_PROVIDER", "crs")
DEFAULT_REPORT_MODEL = os.environ.get("DEXSCREEN_REPORT_MODEL", "gpt-5.4")
DEFAULT_REPORT_REASONING_EFFORT = os.environ.get("DEXSCREEN_REPORT_REASONING_EFFORT", "xhigh")
DEFAULT_REPORT_REASONING_SUMMARY = os.environ.get("DEXSCREEN_REPORT_REASONING_SUMMARY", "auto")
DEFAULT_REPORT_MODEL_INSTRUCTIONS_FILE = os.environ.get(
    "DEXSCREEN_REPORT_MODEL_INSTRUCTIONS_FILE",
    "/home/john/test9/gpt-5.4-friendly-ex-juice-ana500.txt",
)
DEFAULT_REPORT_AUTO_COMPACT_TOKEN_LIMIT = os.environ.get("DEXSCREEN_REPORT_AUTO_COMPACT_TOKEN_LIMIT", "300000")
DEFAULT_REPORT_CONTEXT_WINDOW = os.environ.get("DEXSCREEN_REPORT_CONTEXT_WINDOW", "400000")
DEFAULT_X_PREFETCH_TIMEOUT_SEC = int(os.environ.get("DEXSCREEN_X_PREFETCH_TIMEOUT_SEC", "18"))
DEFAULT_X_PREFETCH_MAX_RESULTS = int(os.environ.get("DEXSCREEN_X_PREFETCH_MAX_RESULTS", "8"))
DEFAULT_PROMO_MAX_TOKENS = int(os.environ.get("DEXSCREEN_PROMO_MAX_TOKENS", "60"))
DEFAULT_PROMO_LIMIT = int(os.environ.get("DEXSCREEN_PROMO_LIMIT", "30"))
DEFAULT_IGNITION_MAX_PAIRS = int(os.environ.get("DEXSCREEN_IGNITION_MAX_PAIRS", "60"))
DEFAULT_BOARD_RANK_MAX_ROWS = int(os.environ.get("DEXSCREEN_BOARD_RANK_MAX_ROWS", "40"))
DEFAULT_BOARD_RANK_TIMEFRAMES = tuple(
    item.strip().lower()
    for item in os.environ.get("DEXSCREEN_BOARD_RANK_TIMEFRAMES", "m5,h1,h6").split(",")
    if item.strip()
)
DEFAULT_DEBOT_ENRICH_CACHE_TTL_SEC = int(os.environ.get("DEXSCREEN_DEBOT_ENRICH_CACHE_TTL_SEC", "600"))
DEFAULT_FAST_MOVER_MIN_1M_DIFF = float(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_1M_DIFF", "20"))
DEFAULT_FAST_MOVER_STRONG_1M_DIFF = float(os.environ.get("DEXSCREEN_FAST_MOVER_STRONG_1M_DIFF", "50"))
DEFAULT_FAST_MOVER_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_M5_CHANGE", "15"))
DEFAULT_FAST_MOVER_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_M5_BUYS", "2"))
DEFAULT_FAST_MOVER_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_MARKET_CAP", "10000"))
DEFAULT_FAST_MOVER_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_LIQUIDITY", "10000"))
DEFAULT_FAST_MOVER_MIN_KOLS = int(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_KOLS", "3"))
DEFAULT_FAST_MOVER_MIN_KOL_HOLDERS = int(os.environ.get("DEXSCREEN_FAST_MOVER_MIN_KOL_HOLDERS", "1"))
DEFAULT_PRECISION_IGNITION_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MIN_M5_CHANGE", "150"))
DEFAULT_PRECISION_IGNITION_MIN_1M_DIFF = float(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MIN_1M_DIFF", "30"))
DEFAULT_PRECISION_IGNITION_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MIN_M5_BUYS", "2"))
DEFAULT_PRECISION_IGNITION_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MIN_LIQUIDITY", "5000"))
DEFAULT_PRECISION_IGNITION_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MAX_MARKET_CAP", "12000"))
DEFAULT_PRECISION_IGNITION_MIN_KOLS = int(os.environ.get("DEXSCREEN_PRECISION_IGNITION_MIN_KOLS", "0"))
DEFAULT_PRECISION_CAPTURE_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MIN_M5_CHANGE", "15"))
DEFAULT_PRECISION_CAPTURE_MAX_M5_CHANGE = float(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MAX_M5_CHANGE", "30"))
DEFAULT_PRECISION_CAPTURE_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MIN_M5_BUYS", "6"))
DEFAULT_PRECISION_CAPTURE_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MIN_LIQUIDITY", "7000"))
DEFAULT_PRECISION_CAPTURE_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MAX_MARKET_CAP", "11000"))
DEFAULT_PRECISION_CAPTURE_MIN_KOLS = int(os.environ.get("DEXSCREEN_PRECISION_CAPTURE_MIN_KOLS", "0"))
DEFAULT_ENTER_100_MIN_1M_DIFF = float(os.environ.get("DEXSCREEN_ENTER_100_MIN_1M_DIFF", "50"))
DEFAULT_ENTER_100_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_MIN_M5_CHANGE", "60"))
DEFAULT_ENTER_100_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_MIN_M5_BUYS", "5"))
DEFAULT_ENTER_100_MIN_LIQUIDITY = float(os.environ.get("DEXSCREEN_ENTER_100_MIN_LIQUIDITY", "5000"))
DEFAULT_ENTER_100_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_MAX_MARKET_CAP", "12000"))
DEFAULT_ENTER_100_EXPANSION_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_EXPANSION_MIN_M5_CHANGE", "120"))
DEFAULT_ENTER_100_EXPANSION_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_EXPANSION_MIN_M5_BUYS", str(DEFAULT_ENTER_100_MIN_M5_BUYS)))
DEFAULT_ENTER_100_EXPANSION_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_EXPANSION_MAX_MARKET_CAP", "50000"))
DEFAULT_ENTER_100_EXPANSION_UNCONFIRMED_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_EXPANSION_UNCONFIRMED_MAX_MARKET_CAP", "20000"))
DEFAULT_ENTER_100_EXPANSION_MIN_CONFIRM_1M_DIFF = float(os.environ.get("DEXSCREEN_ENTER_100_EXPANSION_MIN_CONFIRM_1M_DIFF", "30"))
DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_STRONG_1M_LOW_MC_MAX_MARKET_CAP", "15000"))
DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_1M_DIFF = float(os.environ.get("DEXSCREEN_ENTER_100_STRONG_1M_LOW_MC_MIN_1M_DIFF", "60"))
DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_CHANGE", "65"))
DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_BUYS", "8"))
DEFAULT_ENTER_100_PRE100K_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_MAX_MARKET_CAP", "100000"))
DEFAULT_ENTER_100_PRE100K_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_MIN_M5_CHANGE", "70"))
DEFAULT_ENTER_100_PRE100K_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_MIN_M5_BUYS", "10"))
DEFAULT_ENTER_100_BROAD_MOMENTUM_MIN_CONFIRM_1M_DIFF = float(
    os.environ.get("DEXSCREEN_ENTER_100_BROAD_MOMENTUM_MIN_CONFIRM_1M_DIFF", "20")
)
DEFAULT_ENTER_100_SOCIAL_PRE100K_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_SOCIAL_PRE100K_MAX_MARKET_CAP", "25000"))
DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_SOCIAL_PRE100K_MIN_M5_CHANGE", "70"))
DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_SOCIAL_PRE100K_MIN_M5_BUYS", "8"))
DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_1M_DIFF = float(os.environ.get("DEXSCREEN_ENTER_100_SOCIAL_PRE100K_MIN_1M_DIFF", "30"))
DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_KOLS = int(os.environ.get("DEXSCREEN_ENTER_100_SOCIAL_PRE100K_MIN_KOLS", "3"))
DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100_H1_LOW_MC_MAX_MARKET_CAP", "10000"))
DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_H1_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100_H1_LOW_MC_MIN_H1_CHANGE", "70"))
DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_PRE100_H1_LOW_MC_MIN_M5_BUYS", "3"))
DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_NEAR_100_H1_MIDCAP_MAX_MARKET_CAP", "50000"))
DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_H1_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_NEAR_100_H1_MIDCAP_MIN_H1_CHANGE", "70"))
DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_CHANGE", "30"))
DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_BUYS", "6"))
DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MAX_MARKET_CAP", "15000"))
DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_CHANGE", "25"))
DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_BUYS", "20"))
DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MAX_MARKET_CAP", "15000"))
DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_CHANGE", "25"))
DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_BUYS", "20"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MAX_MARKET_CAP", "100000"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_H1_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_H1_CHANGE", "90"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_CHANGE", "60"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_BUYS", "8"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOLS = int(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOLS", "6"))
DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOL_HOLDERS = int(os.environ.get("DEXSCREEN_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOL_HOLDERS", "3"))
DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MAX_MARKET_CAP", "20000"))
DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_H1_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_H1_CHANGE", "95"))
DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_M5_BUYS", "9"))
DEFAULT_ENTER_100_PRE100K_MIN_H1_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_MIN_H1_CHANGE", "100"))
DEFAULT_ENTER_100_PRE100K_H1_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_H1_MIN_M5_BUYS", "4"))
DEFAULT_ENTER_100_PRE100K_MIN_H6_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_MIN_H6_CHANGE", "100"))
DEFAULT_ENTER_100_PRE100K_H6_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_PRE100K_H6_MIN_M5_BUYS", "4"))
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_MARKET_CAP", "50000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_MARKET_CAP", "100000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_LIQUIDITY", "13000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_HOLDERS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_HOLDERS", "150")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_BUYS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_BUYS", "5")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_CHANGE", "50")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_H6_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_H6_CHANGE", "50")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_1M_DIFF = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_1M_DIFF", "10")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_MARKET_CAP", "80000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_MARKET_CAP", "100000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_LIQUIDITY", "30000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_HOLDERS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_HOLDERS", "700")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_M5_BUYS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_M5_BUYS", "7")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_M5_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_M5_CHANGE", "40")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_H6_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_H6_CHANGE", "80")
)
DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_1M_DIFF = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_1M_DIFF", "10")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_MARKET_CAP", "30000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_MARKET_CAP = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_MARKET_CAP", "50000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_LIQUIDITY = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_LIQUIDITY", "20000")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_HOLDERS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_HOLDERS", "150")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_M5_BUYS = int(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_M5_BUYS", "6")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_M5_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_M5_CHANGE", "20")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H1_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H1_CHANGE", "65")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H6_CHANGE = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H6_CHANGE", "80")
)
DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_1M_DIFF = float(
    os.environ.get("DEXSCREEN_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_1M_DIFF", "10")
)
DEFAULT_ENTER_100_EARLY_LOW_MC_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_ENTER_100_EARLY_LOW_MC_MAX_MARKET_CAP", "8000"))
DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_ENTER_100_EARLY_LOW_MC_MIN_M5_CHANGE", "45"))
DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_ENTER_100_EARLY_LOW_MC_MIN_M5_BUYS", "5"))
DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_KOLS = int(os.environ.get("DEXSCREEN_ENTER_100_EARLY_LOW_MC_MIN_KOLS", "1"))
DEFAULT_BOARD_FAST_REFRESH_INTERVAL_SEC = int(os.environ.get("DEXSCREEN_BOARD_FAST_REFRESH_INTERVAL_SEC", "0"))
DEFAULT_STRONG_M5_SHADOW_MIN_M5_CHANGE = float(os.environ.get("DEXSCREEN_STRONG_M5_SHADOW_MIN_M5_CHANGE", "120"))
DEFAULT_GOLD_DOG_MIN_HOLDERS = int(os.environ.get("DEXSCREEN_GOLD_DOG_MIN_HOLDERS", "100"))
DEFAULT_LATE_GOLD_WATCH_MIN_MARKET_CAP = float(os.environ.get("DEXSCREEN_LATE_GOLD_WATCH_MIN_MARKET_CAP", "100000"))
DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE = float(os.environ.get("DEXSCREEN_LATE_GOLD_WATCH_MIN_CHANGE", "100"))
DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP = float(os.environ.get("DEXSCREEN_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP", "75000"))
DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE = float(os.environ.get("DEXSCREEN_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE", "120"))
DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS = int(os.environ.get("DEXSCREEN_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS", "1"))
DEFAULT_LIVE_GAINER_RECALL_MIN_REFERENCE_MC = float(
    os.environ.get("DEXSCREEN_LIVE_GAINER_RECALL_MIN_REFERENCE_MC", str(int(DEFAULT_LATE_GOLD_WATCH_MIN_MARKET_CAP)))
)
DEFAULT_LIVE_GAINER_RECALL_FIRST100_GRACE_SEC = int(os.environ.get("DEXSCREEN_LIVE_GAINER_RECALL_FIRST100_GRACE_SEC", "60"))
DEFAULT_ALERT_OUTCOME_WINDOW_SEC = int(os.environ.get("DEXSCREEN_ALERT_OUTCOME_WINDOW_SEC", "3600"))
DEFAULT_ALERT_OUTCOME_6H_WINDOW_SEC = int(os.environ.get("DEXSCREEN_ALERT_OUTCOME_6H_WINDOW_SEC", "21600"))
DEFAULT_ALERT_OUTCOME_TARGET_GAIN_PCT = float(os.environ.get("DEXSCREEN_ALERT_OUTCOME_TARGET_GAIN_PCT", "100"))
DEFAULT_UPSTREAM_LIVE_API_URL = str(os.environ.get("DEXSCREEN_UPSTREAM_LIVE_API_URL", "") or "").strip()
FORMAL_ALERT_DETECTORS = ("ENTER_100", "ENTER_500")
DEFAULT_STRATEGY_EXPERIMENT_ID = os.environ.get("DEXSCREEN_STRATEGY_EXPERIMENT_ID", "baseline.quant")
DEFAULT_STRATEGY_BRANCH = os.environ.get("DEXSCREEN_STRATEGY_BRANCH", "mainline/quant-baseline")
DEFAULT_ADJUDICATOR_MODE = os.environ.get("DEXSCREEN_ADJUDICATOR_MODE", "quant_only")
SHADOW_SOURCE_NAMES = ("promo", "ignition", "board_rankings", "movers")
SHADOW_TRANSIENT_SOURCE_FIELDS = {
    "report",
    "candidate_class",
    "decision_path",
    "adjudicator_result",
    "adjudicator_failure_reason",
    "strategy_experiment_id",
    "strategy_branch",
    "adjudicator_mode",
    "token_has_enter_100_alert",
    "token_enter_100_trigger_ts",
    "token_enter_100_market_cap_usd",
    "alert_detector",
    "alert_trigger_ts",
    "alert_market_cap_usd",
    "alert_peak_market_cap_usd_1h",
    "alert_peak_market_cap_ts_1h",
    "alert_gain_pct_1h",
    "alert_outcome_status_1h",
    "alert_outcome_success_1h",
    "alert_window_end_ts_1h",
    "alert_peak_market_cap_usd_6h",
    "alert_peak_market_cap_ts_6h",
    "alert_gain_pct_6h",
    "alert_outcome_status_6h",
    "alert_outcome_success_6h",
    "alert_window_end_ts_6h",
    "alert_gold_dog_status_6h",
    "initial_m5_change_pct",
    "initial_m5_buys",
    "initial_liquidity_usd",
    "initial_market_cap_usd",
    "initial_capture_time",
    "initial_report_gate_source",
    "initial_source_tags",
}
API_USER_AGENT = "Mozilla/5.0"
DEX_PAIR_URL = "https://api.dexscreener.com/latest/dex/pairs/ethereum/{pair}"
DEX_TOKEN_PAIRS_URL = "https://api.dexscreener.com/token-pairs/v1/ethereum/{token}"
DEX_ORDERS_URL = "https://api.dexscreener.com/orders/v1/ethereum/{token}"
LIVE_STATE_PATH = OUTPUT_ROOT / "live_state.json"
REPORT_MIRROR_ROOT = OUTPUT_ROOT / "reports"
TOKEN_RE = re.compile(r"0x[a-fA-F0-9]{40}")
TOKEN_FROM_DEBOT_RE = re.compile(r"debot\.ai/token/[^/]+/(0x[a-fA-F0-9]{40})", re.I)
TOKEN_FROM_DEX_RE = re.compile(r"dexscreener\.com/ethereum/(0x[a-fA-F0-9]{40,64})", re.I)
X_STATUS_PATH_RE = re.compile(r"^/([^/?#]+)/status/(\d+)")


INDEX_HTML = "index.html"
PROMO_JSON = OUTPUT_ROOT / "eth_promo_live.json"
PROMO_HTML = OUTPUT_ROOT / "eth_promo_live.html"
IGNITION_JSON = OUTPUT_ROOT / "eth_ignition_live.json"
MOVERS_JSON = OUTPUT_ROOT / "movers_live.json"
DEFAULT_BACKTEST_OUTPUT_PATH = OUTPUT_ROOT / "report_run_backtest.json"
DEBOT_CACHE_FIELDS = (
    "kols",
    "kol_hold_count",
    "holder_count",
    "smart_wallet_count",
    "report_priority_score",
    "has_kol_holders",
    "debot_status",
    "debot_url",
)
_DEBOT_ENRICH_CACHE: dict[str, tuple[int, dict[str, Any]]] = {}


def load_backtest_surface(path: Path | None = None) -> dict[str, Any]:
    backtest_path = Path(path) if path is not None else DEFAULT_BACKTEST_OUTPUT_PATH
    if not backtest_path.exists():
        return {}
    try:
        payload = json.loads(backtest_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    surface: dict[str, Any] = {}
    if isinstance(payload.get("ignition_gate_comparison"), dict):
        surface["ignition_gate_comparison"] = dict(payload["ignition_gate_comparison"])
    if isinstance(payload.get("precision_capture_gate_comparison"), dict):
        surface["precision_capture_gate_comparison"] = dict(payload["precision_capture_gate_comparison"])
    if isinstance(payload.get("runtime_success_coverage_audit"), dict):
        surface["runtime_success_coverage_audit"] = dict(payload["runtime_success_coverage_audit"])
    if isinstance(payload.get("recommended_runtime_uncovered_shadow_candidate"), dict):
        surface["recommended_runtime_uncovered_shadow_candidate"] = dict(payload["recommended_runtime_uncovered_shadow_candidate"])
    if isinstance(payload.get("recommended_ignition_profile"), dict):
        surface["recommended_ignition_profile"] = dict(payload["recommended_ignition_profile"])
    if isinstance(payload.get("recommended_precision_profile"), dict):
        surface["recommended_precision_profile"] = dict(payload["recommended_precision_profile"])
    if isinstance(payload.get("recommended_precision_next_step"), dict):
        surface["recommended_precision_next_step"] = dict(payload["recommended_precision_next_step"])
    if isinstance(payload.get("recommended_precision_runtime_next_step"), dict):
        surface["recommended_precision_runtime_next_step"] = dict(payload["recommended_precision_runtime_next_step"])
    if isinstance(payload.get("recommended_precision_momentum_overlay"), dict):
        surface["recommended_precision_momentum_overlay"] = dict(payload["recommended_precision_momentum_overlay"])
    if isinstance(payload.get("recommended_precision_runtime_expansion"), dict):
        surface["recommended_precision_runtime_expansion"] = dict(payload["recommended_precision_runtime_expansion"])
    if isinstance(payload.get("ignition_profile_sweep_top"), list):
        surface["ignition_profile_sweep_top"] = list(payload["ignition_profile_sweep_top"])[:5]
    if isinstance(payload.get("precision_profile_sweep_top"), list):
        surface["precision_profile_sweep_top"] = list(payload["precision_profile_sweep_top"])[:5]
    if isinstance(payload.get("precision_momentum_overlay_top"), list):
        surface["precision_momentum_overlay_top"] = list(payload["precision_momentum_overlay_top"])[:5]
    if isinstance(payload.get("precision_runtime_expansion_top"), list):
        surface["precision_runtime_expansion_top"] = list(payload["precision_runtime_expansion_top"])[:5]
    if isinstance(payload.get("runtime_uncovered_shadow_candidates_top"), list):
        surface["runtime_uncovered_shadow_candidates_top"] = list(payload["runtime_uncovered_shadow_candidates_top"])[:5]
    surface["runtime_precision_ignition_gate"] = precision_ignition_gate_settings()
    surface["runtime_precision_capture_gate"] = precision_capture_ignition_gate_settings()
    return surface


@dataclass
class ReportState:
    token_address: str
    status: str = "idle"
    priority: tuple[Any, ...] = field(default_factory=tuple)
    queue_source: str = ""
    created_at: int = 0
    updated_at: int = 0
    queued_at: int = 0
    started_at: int = 0
    finished_at: int = 0
    run_id: str = ""
    run_dir: str = ""
    report_path: str = ""
    report_url: str = ""
    report_excerpt: str = ""
    agent_decision: str = ""
    agent_narrative_trigger: str = ""
    agent_distribution_path: str = ""
    agent_trade_action: str = ""
    last_error: str = ""
    trigger_snapshot: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "token_address": self.token_address,
            "status": self.status,
            "priority": list(self.priority),
            "queue_source": self.queue_source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "queued_at": self.queued_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "run_id": self.run_id,
            "run_dir": self.run_dir,
            "report_path": self.report_path,
            "report_url": self.report_url,
            "report_excerpt": self.report_excerpt,
            "agent_decision": self.agent_decision,
            "agent_narrative_trigger": self.agent_narrative_trigger,
            "agent_distribution_path": self.agent_distribution_path,
            "agent_trade_action": self.agent_trade_action,
            "last_error": self.last_error,
        }


@dataclass
class AdjudicationState:
    token_address: str
    candidate_class: str = ""
    status: str = "idle"
    priority: tuple[Any, ...] = field(default_factory=tuple)
    queue_source: str = ""
    created_at: int = 0
    updated_at: int = 0
    queued_at: int = 0
    started_at: int = 0
    finished_at: int = 0
    decision: str = ""
    adjudicator_result: str = ""
    adjudicator_failure_reason: str = ""
    decision_reason: str = ""
    trigger_snapshot: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "token_address": self.token_address,
            "candidate_class": self.candidate_class,
            "status": self.status,
            "priority": list(self.priority),
            "queue_source": self.queue_source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "queued_at": self.queued_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "decision": self.decision,
            "adjudicator_result": self.adjudicator_result,
            "adjudicator_failure_reason": self.adjudicator_failure_reason,
            "decision_reason": self.decision_reason,
        }


class LiveMonitor:
    def __init__(
        self,
        *,
        config_path: Path,
        host: str,
        port: int,
        scan_interval_sec: int,
        report_concurrency: int,
        adjudication_concurrency: int = DEFAULT_ADJUDICATION_CONCURRENCY,
        auto_enqueue_limit: int = DEFAULT_AUTO_ENQUEUE_LIMIT,
    ) -> None:
        self.config_path = Path(config_path)
        self.host = host
        self.port = int(port)
        self.scan_interval_sec = max(15, int(scan_interval_sec))
        self.report_concurrency = max(1, min(int(report_concurrency), DEFAULT_REPORT_CONCURRENCY))
        self.adjudication_concurrency = max(1, min(int(adjudication_concurrency), 8))
        self.auto_enqueue_limit = max(1, int(auto_enqueue_limit))
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.report_queue: queue.PriorityQueue[tuple[tuple[Any, ...], int, str]] = queue.PriorityQueue()
        self.adjudication_queue: queue.PriorityQueue[tuple[tuple[Any, ...], int, str]] = queue.PriorityQueue()
        self.http_session = requests.Session()
        self.http_session.headers.update({"User-Agent": API_USER_AGENT, "Accept": "application/json"})
        self.upstream_live_api_url = str(os.environ.get("DEXSCREEN_UPSTREAM_LIVE_API_URL", DEFAULT_UPSTREAM_LIVE_API_URL) or "").strip()
        self.runtime_status = "booting"
        self.last_error = ""
        self.last_refresh_at = 0
        self.next_refresh_at = 0
        self.scan_started_at = 0
        self.board: list[dict[str, Any]] = []
        self.board_by_token: dict[str, dict[str, Any]] = {}
        self.report_states: dict[str, ReportState] = {}
        self.adjudication_states: dict[str, AdjudicationState] = {}
        self.last_snapshot_payload: dict[str, Any] = {}
        self.last_scan_duration_sec = 0.0
        self.last_source_timings_sec: dict[str, float] = {}
        self.last_snapshot_duration_sec = 0.0
        self.latest = {
            "promo": {"matches": [], "scanned_at_utc": "", "match_count": 0},
            "ignition": {"matches": [], "scanned_at_utc": "", "match_count": 0},
            "movers": {"movers": [], "generated_at": 0, "count": 0},
            "board_rankings": {"matches": [], "scanned_at_utc": "", "candidate_count": 0},
        }
        self.source_last_fetched_at: dict[str, int] = {
            "promo": 0,
            "ignition": 0,
            "movers": 0,
            "board_rankings": 0,
        }
        self.worker_threads: list[threading.Thread] = []
        self.adjudication_threads: list[threading.Thread] = []
        self.scan_thread: threading.Thread | None = None
        OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
        REPORT_ROOT.mkdir(parents=True, exist_ok=True)
        REPORT_MIRROR_ROOT.mkdir(parents=True, exist_ok=True)
        self._write_frontend_assets()

    def _write_frontend_assets(self) -> None:
        (OUTPUT_ROOT / INDEX_HTML).write_text(render_live_index(api_port=self.port), encoding="utf-8")

    def start_background(self) -> None:
        for idx in range(self.report_concurrency):
            thread = threading.Thread(target=self._worker_loop, name=f"dexscreen-report-{idx+1}", daemon=True)
            thread.start()
            self.worker_threads.append(thread)
        for idx in range(self.adjudication_concurrency):
            adjudication_thread = threading.Thread(
                target=self._adjudication_worker_loop,
                name=f"dexscreen-adjudication-{idx+1}",
                daemon=True,
            )
            adjudication_thread.start()
            self.adjudication_threads.append(adjudication_thread)
        self.scan_thread = threading.Thread(target=self._scan_loop, name="dexscreen-scan-loop", daemon=True)
        self.scan_thread.start()

    def _schedule_adjudication(self, row: dict[str, Any], *, source: str = "scan") -> bool:
        with self.lock:
            return self._enqueue_adjudication_locked(row, source=source)

    def snapshot(self) -> dict[str, Any]:
        snapshot_started = time.perf_counter()
        snapshot_timings: dict[str, float] = {}
        config = DexscreenConfig.from_file(self.config_path)
        store = DexscreenStore(config.db_path)
        snapshot_ts = int(time.time())
        step_started = time.perf_counter()
        outcome_summary = store.summarize_alert_outcomes(current_ts=snapshot_ts)
        snapshot_timings["outcomes"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        strict_outcome_summary = store.summarize_alert_outcomes(current_ts=snapshot_ts, detectors=FORMAL_ALERT_DETECTORS)
        strict_outcome_summary["accuracy_status"] = (
            "measured" if int(strict_outcome_summary.get("completed_alerts") or 0) > 0 else "insufficient_data"
        )
        snapshot_timings["strict_outcomes"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        forward_audit_summary = store.summarize_forward_audits(current_ts=snapshot_ts)
        snapshot_timings["forward_audits"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        backtest_surface = load_backtest_surface()
        snapshot_timings["backtests"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        with self.lock:
            queue_counts = self._queue_counts_locked()
            adjudication_queue_counts = self._adjudication_queue_counts_locked()
            adjudication_summary = self._adjudication_summary_locked()
            board = [self._candidate_with_report_locked(row) for row in self.board]
            runtime_status = self.runtime_status
            last_error = self.last_error
            last_refresh_at = self.last_refresh_at
            next_refresh_at = self.next_refresh_at
            scan_started_at = self.scan_started_at
            last_scan_duration_sec = self.last_scan_duration_sec
            last_source_timings_sec = self.last_source_timings_sec
            sources = self.latest
        snapshot_timings["board_payload"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        live_gainer_recall = build_live_gainer_recall(board, store=store, current_ts=snapshot_ts)
        snapshot_timings["live_gainer_recall"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        live_gainer_recall_counterfactual = build_live_gainer_recall_counterfactual(
            live_gainer_recall,
            gold_hunter_output_dir=OUTPUT_ROOT / "gold_hunter",
            source_db_path=config.db_path,
            current_ts=snapshot_ts,
        )
        snapshot_timings["live_gainer_recall_counterfactual"] = round(time.perf_counter() - step_started, 3)
        step_started = time.perf_counter()
        coverage_alerts = build_coverage_alerts(board)
        gold_like_unalerted = build_gold_like_unalerted(board)
        late_gold_watch = build_late_gold_watch_alerts(board)
        snapshot_timings["coverage_lists"] = round(time.perf_counter() - step_started, 3)
        payload = {
            "ok": True,
            "runtime_status": runtime_status,
            "last_error": last_error,
            "last_refresh_at": last_refresh_at,
            "next_refresh_at": next_refresh_at,
            "scan_started_at": scan_started_at,
            "scan_interval_sec": self.scan_interval_sec,
            "last_scan_duration_sec": last_scan_duration_sec,
            "last_source_timings_sec": last_source_timings_sec,
            "last_snapshot_duration_sec": self.last_snapshot_duration_sec,
            "queue": queue_counts,
            "report_queue": queue_counts,
            "adjudication_queue": adjudication_queue_counts,
            "adjudication_summary": adjudication_summary,
            "sources": sources,
            "outcomes": outcome_summary,
            "strict_outcomes": strict_outcome_summary,
            "forward_audits": forward_audit_summary,
            "backtests": backtest_surface,
            "live_gainer_recall": live_gainer_recall,
            "live_gainer_recall_counterfactual": live_gainer_recall_counterfactual,
            "coverage_alerts": coverage_alerts,
            "gold_like_unalerted": gold_like_unalerted,
            "late_gold_watch": late_gold_watch,
            "board": board,
        }
        step_started = time.perf_counter()
        try:
            payload["gold_hunter_export"] = load_gold_hunter_export(OUTPUT_ROOT / "gold_hunter")
        except Exception as exc:  # pragma: no cover - runtime guard
            payload["gold_hunter_export"] = {"ok": False, "error": str(exc)}
            payload["last_error"] = (
                f"{payload.get('last_error')} | gold_hunter_export: {exc}"
                if payload.get("last_error")
                else f"gold_hunter_export: {exc}"
            )
        snapshot_timings["gold_hunter_load"] = round(time.perf_counter() - step_started, 3)
        payload["snapshot_duration_sec"] = round(time.perf_counter() - snapshot_started, 3)
        payload["last_snapshot_duration_sec"] = payload["snapshot_duration_sec"]
        snapshot_timings["write_state"] = 0.0
        payload["snapshot_timings_sec"] = snapshot_timings
        step_started = time.perf_counter()
        LIVE_STATE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload["snapshot_timings_sec"]["write_state"] = round(time.perf_counter() - step_started, 3)
        self.last_snapshot_duration_sec = payload["snapshot_duration_sec"]
        self.last_snapshot_payload = payload
        return payload

    def cached_snapshot(self) -> dict[str, Any]:
        if self.last_snapshot_payload:
            return self.last_snapshot_payload
        if LIVE_STATE_PATH.is_file():
            try:
                return json.loads(LIVE_STATE_PATH.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
        return self.snapshot()

    def _shadow_source_enabled(self) -> bool:
        return bool(self.upstream_live_api_url)

    def _fetch_shadow_sources(self) -> tuple[dict[str, dict[str, Any]], list[str], dict[str, float]]:
        if not self._shadow_source_enabled():
            raise RuntimeError("shadow_upstream_live_api_not_configured")
        started = time.perf_counter()
        payload = fetch_json(self.http_session, self.upstream_live_api_url)
        source_timings = {"shadow_upstream_fetch": round(time.perf_counter() - started, 3)}
        if not isinstance(payload, dict):
            raise RuntimeError("shadow_upstream_payload_not_dict")
        return _shadow_sources_from_upstream_payload(payload), _shadow_upstream_warnings(payload), source_timings

    def _scan_from_shadow_sources(self, *, config: DexscreenConfig, scan_started_perf: float) -> None:
        shadow_sources, scan_warnings, source_timings = self._fetch_shadow_sources()
        cycle_started_at = int(time.time())
        for source_name in SHADOW_SOURCE_NAMES:
            self.source_last_fetched_at[source_name] = cycle_started_at
        self._finish_scan_cycle(
            config=config,
            promo=shadow_sources["promo"],
            ignition=shadow_sources["ignition"],
            movers=shadow_sources["movers"],
            board_rankings=shadow_sources["board_rankings"],
            scan_warnings=scan_warnings,
            source_timings=source_timings,
            scan_started_perf=scan_started_perf,
        )

    def enqueue_visible(self) -> dict[str, Any]:
        with self.lock:
            queued = 0
            skipped = 0
            for row in self.board[: self.auto_enqueue_limit]:
                if not row_is_report_dispatch_eligible(row):
                    skipped += 1
                    continue
                if self._enqueue_candidate_locked(row, source="visible"):
                    queued += 1
                else:
                    skipped += 1
            return {"queued": queued, "skipped": skipped}

    def enqueue_manual(self, raw: str) -> dict[str, Any]:
        token = extract_token_address(raw)
        if not token:
            return {"ok": False, "error": "invalid_token"}
        with self.lock:
            row = self.board_by_token.get(token.lower())
            if row is None or not row_is_report_dispatch_eligible(row):
                return {"ok": False, "error": "not_report_eligible", "token_address": token}
            ok = self._enqueue_candidate_locked(row, source="manual")
            return {"ok": ok, "token_address": token}

    def report_for_token(self, token_address: str) -> dict[str, Any]:
        token = str(token_address or "").strip().lower()
        with self.lock:
            state = self.report_states.get(token)
            if state is None:
                return {"ok": False, "error": "not_found", "token_address": token}
            payload = state.as_dict()
        markdown = ""
        report_path_raw = str(payload.get("report_path") or "").strip()
        report_path = Path(report_path_raw) if report_path_raw else None
        if report_path is not None and report_path.is_file():
            markdown = report_path.read_text(encoding="utf-8", errors="replace")
        payload["markdown"] = markdown
        payload["ok"] = True
        return payload

    def _scan_loop(self) -> None:
        full_due_at = int(time.time())
        board_fast_interval = self._board_rank_fast_refresh_interval_sec()
        board_due_at = full_due_at + board_fast_interval if board_fast_interval > 0 else None
        while not self.stop_event.is_set():
            now_ts = int(time.time())
            if now_ts >= full_due_at:
                started = now_ts
                try:
                    self._scan_once()
                except Exception as exc:  # pragma: no cover - runtime guard
                    with self.lock:
                        self.runtime_status = "error"
                        self.last_error = str(exc)
                        self.last_refresh_at = int(time.time())
                        self.next_refresh_at = self.last_refresh_at + self.scan_interval_sec
                    self.snapshot()
                full_due_at = started + self.scan_interval_sec
                if board_due_at is not None:
                    board_due_at = int(time.time()) + board_fast_interval
                continue
            if board_due_at is not None and now_ts >= board_due_at:
                try:
                    self._scan_board_rankings_only_once()
                except Exception as exc:  # pragma: no cover - runtime guard
                    with self.lock:
                        self.runtime_status = "error"
                        self.last_error = str(exc)
                        self.last_refresh_at = int(time.time())
                        self.next_refresh_at = self.last_refresh_at + board_fast_interval
                    self.snapshot()
                board_due_at = int(time.time()) + board_fast_interval
                continue
            next_due_at = full_due_at
            if board_due_at is not None:
                next_due_at = min(next_due_at, board_due_at)
            remaining = max(1, next_due_at - int(time.time()))
            self.stop_event.wait(remaining)

    def _scan_once(self) -> None:
        scan_started_perf = time.perf_counter()
        source_timings: dict[str, float] = {}
        config = DexscreenConfig.from_file(self.config_path)
        with self.lock:
            self.runtime_status = "scanning"
            self.last_error = ""
            self.scan_started_at = int(time.time())
        if self._shadow_source_enabled():
            self._scan_from_shadow_sources(config=config, scan_started_perf=scan_started_perf)
            return
        scan_warnings: list[str] = []
        promo = dict(self.latest.get("promo") or {"matches": [], "scanned_at_utc": "", "match_count": 0})
        ignition = dict(self.latest.get("ignition") or {"matches": [], "scanned_at_utc": "", "match_count": 0})
        movers = dict(self.latest.get("movers") or {"generated_at": 0, "count": 0, "movers": []})
        board_rankings = dict(
            self.latest.get("board_rankings") or {"matches": [], "scanned_at_utc": "", "candidate_count": 0}
        )
        cycle_started_at = int(time.time())
        def fetch_movers() -> dict[str, Any]:
            movers_rows = poll_movers_once(config)
            return {
                "generated_at": int(time.time()),
                "count": len(movers_rows),
                "movers": movers_rows,
            }

        source_specs = {
            "promo": (lambda: scan_eth_promos(self._promo_args()), promo),
            "ignition": (lambda: scan_eth_ignition(self._ignition_args()), ignition),
            "board_rankings": (
                lambda: scan_eth_board_rankings(timeout=self._ignition_args().timeout),
                board_rankings,
            ),
            "movers": (fetch_movers, movers),
        }
        source_results: dict[str, Any] = {}
        due_source_specs: dict[str, tuple[Any, Any]] = {}
        for source_name, spec in source_specs.items():
            if self._source_fetch_is_due(source_name, cycle_started_at):
                due_source_specs[source_name] = spec
            else:
                source_results[source_name] = spec[1]
                source_timings[source_name] = 0.0

        fetched_results, source_warnings, fetched_timings = run_timed_source_fetches(due_source_specs)
        source_results.update(fetched_results)
        source_timings.update(fetched_timings)
        for source_name in due_source_specs:
            self.source_last_fetched_at[source_name] = cycle_started_at
        scan_warnings.extend(source_warnings)
        fetch_error_sources = {
            warning.split(":", 1)[0].strip()
            for warning in source_warnings
            if ":" in warning
        }
        payload_warning_sources = set(due_source_specs).difference(fetch_error_sources)
        promo = dict(source_results.get("promo") or promo)
        ignition = dict(source_results.get("ignition") or ignition)
        board_rankings = dict(source_results.get("board_rankings") or board_rankings)
        movers = dict(source_results.get("movers") or movers)
        for source_name, source_payload in (
            ("promo", promo),
            ("ignition", ignition),
            ("board_rankings", board_rankings),
            ("movers", movers),
        ):
            if source_name not in payload_warning_sources:
                continue
            if not isinstance(source_payload, dict):
                continue
            for warning in source_payload.get("warnings") or []:
                scan_warnings.append(f"{source_name}: {warning}")
        self._finish_scan_cycle(
            config=config,
            promo=promo,
            ignition=ignition,
            movers=movers,
            board_rankings=board_rankings,
            scan_warnings=scan_warnings,
            source_timings=source_timings,
            scan_started_perf=scan_started_perf,
        )

    def _scan_board_rankings_only_once(self) -> None:
        scan_started_perf = time.perf_counter()
        config = DexscreenConfig.from_file(self.config_path)
        with self.lock:
            self.runtime_status = "scanning"
            self.last_error = ""
            self.scan_started_at = int(time.time())
        if self._shadow_source_enabled():
            self._scan_from_shadow_sources(config=config, scan_started_perf=scan_started_perf)
            return
        promo = dict(self.latest.get("promo") or {"matches": [], "scanned_at_utc": "", "match_count": 0})
        ignition = dict(self.latest.get("ignition") or {"matches": [], "scanned_at_utc": "", "match_count": 0})
        movers = dict(self.latest.get("movers") or {"generated_at": 0, "count": 0, "movers": []})
        board_rankings = dict(
            self.latest.get("board_rankings") or {"matches": [], "scanned_at_utc": "", "candidate_count": 0}
        )
        cycle_started_at = int(time.time())
        source_timings = {
            "promo": 0.0,
            "ignition": 0.0,
            "movers": 0.0,
        }
        fetched_results, source_warnings, fetched_timings = run_timed_source_fetches(
            {
                "board_rankings": (
                    lambda: scan_eth_board_rankings(timeout=self._ignition_args().timeout),
                    board_rankings,
                )
            }
        )
        board_rankings = dict(fetched_results.get("board_rankings") or board_rankings)
        source_timings.update(fetched_timings)
        self.source_last_fetched_at["board_rankings"] = cycle_started_at
        scan_warnings = list(source_warnings)
        if "board_rankings" not in {
            warning.split(":", 1)[0].strip()
            for warning in source_warnings
            if ":" in warning
        }:
            for warning in board_rankings.get("warnings") or []:
                scan_warnings.append(f"board_rankings: {warning}")
        self._finish_scan_cycle(
            config=config,
            promo=promo,
            ignition=ignition,
            movers=movers,
            board_rankings=board_rankings,
            scan_warnings=scan_warnings,
            source_timings=source_timings,
            scan_started_perf=scan_started_perf,
        )

    def _finish_scan_cycle(
        self,
        *,
        config: DexscreenConfig,
        promo: dict[str, Any],
        ignition: dict[str, Any],
        movers: dict[str, Any],
        board_rankings: dict[str, Any],
        scan_warnings: list[str],
        source_timings: dict[str, float],
        scan_started_perf: float,
    ) -> None:
        MOVERS_JSON.write_text(json.dumps(movers, ensure_ascii=False, indent=2), encoding="utf-8")
        step_started = time.perf_counter()
        board = merge_candidate_rows(promo=promo, ignition=ignition, movers=movers, board_rankings=board_rankings)
        with self.lock:
            adjudication_states = dict(self.adjudication_states)
        board = enrich_board_with_alert_outcomes(
            board,
            store=DexscreenStore(config.db_path),
            current_ts=int(time.time()),
            adjudication_states=adjudication_states,
            adjudication_scheduler=self._schedule_adjudication,
        )
        source_timings["merge_enrich"] = round(time.perf_counter() - step_started, 3)
        next_refresh_interval = self._next_refresh_interval_sec()
        with self.lock:
            self.latest = {"promo": promo, "ignition": ignition, "movers": movers, "board_rankings": board_rankings}
            self.board = board
            self.board_by_token = {str(row.get("token_address") or "").lower(): row for row in board}
            self.runtime_status = "degraded" if scan_warnings else "ok"
            self.last_error = " | ".join(scan_warnings)
            self.last_refresh_at = int(time.time())
            self.next_refresh_at = self.last_refresh_at + next_refresh_interval
            self.scan_started_at = 0
            self.last_scan_duration_sec = round(time.perf_counter() - scan_started_perf, 3)
            self.last_source_timings_sec = source_timings
            self._auto_enqueue_locked(board)
        self.snapshot()

    def _source_refresh_intervals_sec(self) -> dict[str, int]:
        base = max(20, int(self.scan_interval_sec))
        return {
            "board_rankings": base,
            "ignition": max(base, 40),
            "movers": max(base, 40),
            "promo": max(base, 60),
        }

    def _source_fetch_is_due(self, source_name: str, now_ts: int) -> bool:
        min_interval = int(self._source_refresh_intervals_sec().get(source_name, self.scan_interval_sec))
        last_fetched = int(self.source_last_fetched_at.get(source_name, 0) or 0)
        return last_fetched <= 0 or (int(now_ts) - last_fetched) >= min_interval

    def _board_rank_fast_refresh_interval_sec(self) -> int:
        explicit = int(DEFAULT_BOARD_FAST_REFRESH_INTERVAL_SEC or 0)
        if explicit > 0:
            return explicit if explicit < int(self.scan_interval_sec) else 0
        return 20 if self.scan_interval_sec > 20 else 0

    def _next_refresh_interval_sec(self) -> int:
        board_fast_interval = self._board_rank_fast_refresh_interval_sec()
        if board_fast_interval > 0:
            return min(self.scan_interval_sec, board_fast_interval)
        return self.scan_interval_sec

    def _auto_enqueue_locked(self, board: list[dict[str, Any]]) -> None:
        for row in board[: self.auto_enqueue_limit]:
            if not row_is_report_dispatch_eligible(row):
                continue
            self._enqueue_candidate_locked(row, source="auto")

    def _enqueue_candidate_locked(self, row: dict[str, Any], *, source: str) -> bool:
        token = str(row.get("token_address") or "").strip().lower()
        if not token:
            return False
        if not row_is_report_dispatch_eligible(row):
            state = self.report_states.get(token)
            if state is None:
                now = int(time.time())
                self.report_states[token] = ReportState(token_address=token, status="idle", created_at=now, updated_at=now)
            return False
        state = self.report_states.get(token)
        now = int(time.time())
        priority = report_priority_tuple(row)
        if state is None:
            state = ReportState(token_address=token, status="idle", created_at=now)
            self.report_states[token] = state
        if state.status in {"queued", "running", "done"}:
            return False
        state.trigger_snapshot = dict(row)
        state.status = "queued"
        state.priority = priority
        state.queue_source = source
        state.queued_at = now
        state.updated_at = now
        state.last_error = ""
        self.report_queue.put((priority, now, token))
        return True

    def _worker_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                _, _, token = self.report_queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self._run_report(token)
            finally:
                self.report_queue.task_done()

    def _adjudication_worker_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                _, _, token = self.adjudication_queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self._run_adjudication(token)
            finally:
                self.adjudication_queue.task_done()

    def _run_adjudication(self, token: str) -> None:
        with self.lock:
            state = self.adjudication_states.get(token)
            if state is None or state.status != "queued":
                return
            state.status = "running"
            state.started_at = int(time.time())
            state.updated_at = state.started_at
            row = dict(state.trigger_snapshot)
            candidate_class = str(state.candidate_class or classify_narrative_candidate(row))
        fallback_reason = ""
        try:
            summary = build_report_summary(row)
            x_ca_prefetch = prefetch_x_ca_evidence(row, summary)
            fast_report = build_prefetch_fallback_report(
                row,
                summary,
                _pair_payload_from_row(row),
                x_ca_prefetch,
                reason="adjudication_fast_prefetch",
            )
            parsed = parse_agent_alert_decision(fast_report)
            decision = fast_prefetch_decision_for_candidate_class(
                candidate_class,
                parsed=parsed,
                x_ca_prefetch=x_ca_prefetch,
            )
            if decision is None:
                fallback_reason = "inconclusive"
                decision = timeout_decision_for_candidate_class(candidate_class)
        except Exception:
            fallback_reason = "source_fetch_error"
            decision = timeout_decision_for_candidate_class(candidate_class)
        if fallback_reason:
            decision = dict(decision)
            decision["adjudicator_failure_reason"] = fallback_reason
            if decision.get("adjudicator_result") == "timeout_allow":
                decision["adjudicator_result"] = "fast_prefetch_fallback_allow"
            elif decision.get("adjudicator_result") == "timeout_no_promote":
                decision["adjudicator_result"] = "fast_prefetch_fallback_no_promote"
            if not str(decision.get("decision_reason") or "").strip():
                decision["decision_reason"] = f"fast_prefetch_{fallback_reason}"
        decision = apply_preholder_boundary_strict_override(row, decision)
        with self.lock:
            state = self.adjudication_states.get(token)
            if state is None:
                return
            state.status = "done"
            state.finished_at = int(time.time())
            state.updated_at = state.finished_at
            state.decision = str(decision.get("decision") or "")
            state.adjudicator_result = str(decision.get("adjudicator_result") or "")
            state.adjudicator_failure_reason = str(decision.get("adjudicator_failure_reason") or "")
            state.decision_reason = str(decision.get("decision_reason") or "")

    def _enqueue_adjudication_locked(self, row: dict[str, Any], *, source: str = "auto") -> bool:
        token = str(row.get("token_address") or "").strip().lower()
        if not token:
            return False
        candidate_class = classify_narrative_candidate(row)
        if candidate_class not in {BOUNDARY_FORMAL_CLASS, PROMOTABLE_NEAR_MISS_CLASS}:
            return False
        state = self.adjudication_states.get(token)
        now = int(time.time())
        priority = report_priority_tuple(row)
        if state is None:
            state = AdjudicationState(token_address=token, created_at=now)
            self.adjudication_states[token] = state
        if state.status in {"queued", "running"}:
            return False
        state.candidate_class = candidate_class
        state.status = "queued"
        state.priority = priority
        state.queue_source = source
        state.queued_at = now
        state.updated_at = now
        state.trigger_snapshot = dict(row)
        state.decision = ""
        state.adjudicator_result = ""
        state.adjudicator_failure_reason = ""
        state.decision_reason = ""
        self.adjudication_queue.put((priority, now, token))
        return True

    def _run_report(self, token: str) -> None:
        row: dict[str, Any] | None = None
        with self.lock:
            state = self.report_states.get(token)
            current_row = self.board_by_token.get(token)
            if state is None or state.status != "queued" or current_row is None:
                return
            if not row_is_report_dispatch_eligible(current_row):
                state.status = "idle"
                state.updated_at = int(time.time())
                state.last_error = "not_report_eligible_current"
                should_return = True
            else:
                row = add_initial_capture_fields(current_row, state.trigger_snapshot)
                state.status = "running"
                state.started_at = int(time.time())
                state.updated_at = state.started_at
                should_return = False
        self.snapshot()
        if should_return or row is None:
            return
        summary = build_report_summary(row)
        x_ca_prefetch: dict[str, Any]
        try:
            x_ca_prefetch = prefetch_x_ca_evidence(row, summary)
            fast_report = build_prefetch_fallback_report(
                row,
                summary,
                _pair_payload_from_row(row),
                x_ca_prefetch,
                reason="fast_prefetch",
            )
            should_snapshot = False
            with self.lock:
                state = self.report_states[token]
                if state.status == "running":
                    state.report_excerpt = compact_report_excerpt(fast_report)
                    apply_agent_alert_decision(state, fast_report)
                    state.updated_at = int(time.time())
                    should_snapshot = True
            if should_snapshot:
                self.snapshot()
        except Exception as exc:
            x_ca_prefetch = {"status": "error", "error": str(exc)[:240], "results": []}
        try:
            result = generate_report_run(row, x_ca_prefetch=x_ca_prefetch)
            with self.lock:
                state = self.report_states[token]
                state.status = "done"
                state.finished_at = int(time.time())
                state.updated_at = state.finished_at
                state.run_id = result["run_id"]
                state.run_dir = result["run_dir"]
                state.report_path = result["report_path"]
                state.report_url = result["report_url"]
                state.report_excerpt = result["excerpt"]
                parsed_agent_fields = {
                    key: str(result.get(key) or "")
                    for key in (
                        "agent_decision",
                        "agent_narrative_trigger",
                        "agent_distribution_path",
                        "agent_trade_action",
                    )
                    if result.get(key)
                }
                apply_agent_alert_decision(
                    state,
                    result.get("excerpt", ""),
                    parsed_agent_fields or None,
                )
            self.snapshot()
        except Exception as exc:  # pragma: no cover - runtime guard
            with self.lock:
                state = self.report_states[token]
                state.status = "failed"
                state.finished_at = int(time.time())
                state.updated_at = state.finished_at
                state.last_error = str(exc)
            self.snapshot()

    def _queue_counts_locked(self) -> dict[str, int]:
        queued = running = done = failed = 0
        for state in self.report_states.values():
            if state.status == "queued":
                queued += 1
            elif state.status == "running":
                running += 1
            elif state.status == "done":
                done += 1
            elif state.status == "failed":
                failed += 1
        return {
            "depth": queued + running,
            "queued": queued,
            "running": running,
            "done": done,
            "failed": failed,
            "known": len(self.report_states),
        }

    def _adjudication_queue_counts_locked(self) -> dict[str, int]:
        queued = running = done = failed = 0
        for state in self.adjudication_states.values():
            if state.status == "queued":
                queued += 1
            elif state.status == "running":
                running += 1
            elif state.status == "done":
                done += 1
            elif state.status == "failed":
                failed += 1
        return {
            "depth": queued + running,
            "queued": queued,
            "running": running,
            "done": done,
            "failed": failed,
            "known": len(self.adjudication_states),
        }

    def _adjudication_summary_locked(self) -> dict[str, Any]:
        by_candidate_class: dict[str, int] = {}
        by_status: dict[str, int] = {}
        by_decision: dict[str, int] = {}
        by_adjudicator_result: dict[str, int] = {}
        for state in self.adjudication_states.values():
            candidate_class = str(state.candidate_class or "").strip() or "unknown"
            by_candidate_class[candidate_class] = by_candidate_class.get(candidate_class, 0) + 1
            status = str(state.status or "").strip() or "unknown"
            by_status[status] = by_status.get(status, 0) + 1
            decision = str(state.decision or "").strip()
            if decision:
                by_decision[decision] = by_decision.get(decision, 0) + 1
            result = str(state.adjudicator_result or "").strip()
            if result:
                by_adjudicator_result[result] = by_adjudicator_result.get(result, 0) + 1
        return {
            "by_candidate_class": by_candidate_class,
            "by_status": by_status,
            "by_decision": by_decision,
            "by_adjudicator_result": by_adjudicator_result,
        }

    def _candidate_with_report_locked(self, row: dict[str, Any]) -> dict[str, Any]:
        token = str(row.get("token_address") or "").lower()
        state = self.report_states.get(token)
        payload = add_initial_capture_fields(row, state.trigger_snapshot if state is not None else {})
        payload["report"] = state.as_dict() if state is not None else {"status": "idle", "token_address": token}
        return payload

    def _promo_args(self) -> argparse.Namespace:
        return SimpleNamespace(
            chain="ethereum",
            max_market_cap=500_000.0,
            min_liquidity=0.0,
            max_tokens=DEFAULT_PROMO_MAX_TOKENS,
            limit=DEFAULT_PROMO_LIMIT,
            timeout=30.0,
            output_json=PROMO_JSON,
            output_html=PROMO_HTML,
        )

    def _ignition_args(self) -> argparse.Namespace:
        return SimpleNamespace(
            min_m5_change=15.0,
            min_m5_buys=2,
            min_market_cap=10_000.0,
            min_liquidity=5_000.0,
            max_pairs=DEFAULT_IGNITION_MAX_PAIRS,
            timeout=30.0,
            include_fetched=False,
            output=IGNITION_JSON,
        )


class LiveHandler(BaseHTTPRequestHandler):
    monitor: LiveMonitor | None = None

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        monitor = self.monitor
        if monitor is None:
            self._json(500, {"ok": False, "error": "monitor_unavailable"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/api/live":
            self._json(200, monitor.cached_snapshot())
            return
        if path == "/api/live.strict_outcomes":
            payload = monitor.snapshot()
            self._json(200, {"ok": True, "strict_outcomes": payload.get("strict_outcomes") or {}})
            return
        if path == "/api/live.gold_like_unalerted":
            payload = monitor.snapshot()
            self._json(200, {"ok": True, "gold_like_unalerted": payload.get("gold_like_unalerted") or []})
            return
        if path == "/api/live.late_gold_watch":
            payload = monitor.snapshot()
            self._json(200, {"ok": True, "late_gold_watch": payload.get("late_gold_watch") or []})
            return
        if path == "/api/live.gainer_recall":
            payload = monitor.snapshot()
            self._json(200, {"ok": True, "live_gainer_recall": payload.get("live_gainer_recall") or {}})
            return
        if path == "/api/promo":
            self._json(200, monitor.latest.get("promo") or {})
            return
        if path == "/api/ignition":
            self._json(200, monitor.latest.get("ignition") or {})
            return
        if path == "/api/movers":
            self._json(200, monitor.latest.get("movers") or {})
            return
        if path == "/api/board-rankings":
            self._json(200, monitor.latest.get("board_rankings") or {})
            return
        if path == "/api/report":
            token = (query.get("token") or [""])[0]
            payload = monitor.report_for_token(token)
            self._json(200 if payload.get("ok") else 404, payload)
            return
        if path == "/api/enqueue-visible":
            payload = monitor.enqueue_visible()
            self._json(200, {"ok": True, **payload})
            return
        if path == "/api/enqueue":
            raw = (query.get("token") or query.get("value") or [""])[0]
            payload = monitor.enqueue_manual(raw)
            self._json(200 if payload.get("ok") else 400, payload)
            return
        self._json(200, {"ok": True, "routes": ["/api/live", "/api/live.strict_outcomes", "/api/live.gainer_recall", "/api/live.gold_like_unalerted", "/api/live.late_gold_watch", "/api/promo", "/api/ignition", "/api/movers", "/api/board-rankings", "/api/report?token=0x...", "/api/enqueue-visible", "/api/enqueue?token=0x..."]})

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        print(fmt % args, flush=True)


def iso_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def safe_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _candidate_from_board_rank_row(row: BoardRow) -> dict[str, Any]:
    raw = dict(row.raw_json or {})
    changes = raw.get("priceChange") if isinstance(raw.get("priceChange"), dict) else {}
    volume = raw.get("volume") if isinstance(raw.get("volume"), dict) else {}
    tx_m5 = ((raw.get("txns") or {}).get("m5") or {}) if isinstance(raw.get("txns"), dict) else {}
    liquidity = raw.get("liquidity") if isinstance(raw.get("liquidity"), dict) else {}
    gate = f"dex_rank_{row.timeframe}"
    return {
        "chain": raw.get("chainId") or "ethereum",
        "dex": raw.get("dexId"),
        "pair": row.pair_address,
        "token": row.token_address,
        "symbol": row.symbol,
        "name": row.token_name,
        "quote_symbol": ((raw.get("quoteToken") or {}).get("symbol") if isinstance(raw.get("quoteToken"), dict) else ""),
        "price_usd": safe_float(row.price_usd),
        "market_cap_usd": safe_float(row.market_cap_usd or row.fdv_usd),
        "fdv_usd": safe_float(row.fdv_usd),
        "liquidity_usd": safe_float(row.liquidity_usd or (liquidity or {}).get("usd")),
        "volume_m5_usd": safe_float((volume or {}).get("m5")),
        "volume_h1_usd": safe_float((volume or {}).get("h1")),
        "m5_change_pct": safe_float((changes or {}).get("m5")),
        "h1_change_pct": safe_float((changes or {}).get("h1")),
        "h6_change_pct": safe_float((changes or {}).get("h6")),
        "one_minute_diff_pct": 0.0,
        "m5_buys": safe_int((tx_m5 or {}).get("buys")),
        "m5_sells": safe_int((tx_m5 or {}).get("sells")),
        "timeframe": row.timeframe,
        "board_rank": row.board_rank,
        "scanned_at_ts": row.scanned_at_ts,
        "report_gate_source": gate,
        "report_gate_hits": [gate],
        "report_gate": {
            "source": gate,
            "rank_by": row.timeframe,
            "board_rank": row.board_rank,
            "price_change_pct": row.price_change_pct,
        },
        "url": raw.get("url") or f"https://dexscreener.com/ethereum/{row.pair_address}",
    }


def _board_rank_candidate_passes_prefilter(row: dict[str, Any]) -> bool:
    if not str(row.get("token") or "").strip() or not str(row.get("pair") or "").strip():
        return False
    if safe_float(row.get("liquidity_usd")) < DEFAULT_ENTER_100_MIN_LIQUIDITY:
        return False
    market_cap = safe_float(row.get("market_cap_usd"))
    if market_cap <= 0:
        return False
    m5_change = safe_float(row.get("m5_change_pct"))
    h1_change = safe_float(row.get("h1_change_pct"))
    h6_change = safe_float(row.get("h6_change_pct"))
    max_change = max(m5_change, h1_change, h6_change)
    if market_cap >= DEFAULT_LATE_GOLD_WATCH_MIN_MARKET_CAP:
        return max_change > 3.0
    return (
        m5_change >= DEFAULT_ENTER_100_PRE100K_MIN_M5_CHANGE
        or h1_change >= DEFAULT_ENTER_100_PRE100K_MIN_H1_CHANGE
        or h6_change >= DEFAULT_ENTER_100_PRE100K_MIN_H6_CHANGE
    )


def enrich_rows_with_cached_debot(
    rows: list[dict[str, Any]],
    *,
    chain: str,
    token_key: str,
    now_ts: int | None = None,
) -> list[dict[str, Any]]:
    now = int(now_ts or time.time())
    enriched: list[dict[str, Any] | None] = [None] * len(rows)
    misses: list[dict[str, Any]] = []
    miss_indexes: list[int] = []

    for index, row in enumerate(rows):
        token = str(row.get(token_key) or "").strip().lower()
        cached = _DEBOT_ENRICH_CACHE.get(token) if token else None
        if cached is not None and now - int(cached[0]) <= DEFAULT_DEBOT_ENRICH_CACHE_TTL_SEC:
            merged = dict(row)
            merged.update(cached[1])
            enriched[index] = merged
            continue
        misses.append(row)
        miss_indexes.append(index)

    if misses:
        fresh_rows = enrich_rows_with_debot_kol(misses, chain=chain, token_key=token_key)
        for index, fresh in zip(miss_indexes, fresh_rows):
            token = str(fresh.get(token_key) or "").strip().lower()
            cached_fields = {field: fresh.get(field) for field in DEBOT_CACHE_FIELDS if field in fresh}
            if token:
                _DEBOT_ENRICH_CACHE[token] = (now, cached_fields)
            enriched[index] = fresh

    return [row for row in enriched if row is not None]


def scan_eth_board_rankings(
    *,
    timeframes: tuple[str, ...] = DEFAULT_BOARD_RANK_TIMEFRAMES,
    max_rows: int = DEFAULT_BOARD_RANK_MAX_ROWS,
    timeout: float = 30.0,
) -> dict[str, Any]:
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "text/html,*/*"})
    scanned_at_ts = int(time.time())
    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    fetched_counts: dict[str, int] = {}
    for timeframe in timeframes:
        try:
            rows = fetch_positive_board_rows(
                timeframe=timeframe,
                scanned_at_ts=scanned_at_ts,
                session=session,
                timeout=timeout,
            )
        except Exception as exc:
            warnings.append(f"{timeframe}: {exc}")
            continue
        fetched_counts[timeframe] = len(rows)
        for row in rows[: max(1, int(max_rows))]:
            candidate = _candidate_from_board_rank_row(row)
            if _board_rank_candidate_passes_prefilter(candidate):
                candidates.append(candidate)

    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for row in candidates:
        key = (
            str(row.get("token") or "").lower(),
            str(row.get("pair") or "").lower(),
            str(row.get("report_gate_source") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)

    enriched = enrich_rows_with_cached_debot(deduped, chain="eth", token_key="token", now_ts=scanned_at_ts)
    return {
        "scanned_at_utc": datetime.fromtimestamp(scanned_at_ts, UTC).isoformat(timespec="seconds"),
        "timeframes": list(timeframes),
        "max_rows": int(max_rows),
        "fetched_counts": fetched_counts,
        "candidate_count": len(enriched),
        "warnings": warnings,
        "matches": enriched,
    }


def parse_time_ms(value: Any) -> int:
    if isinstance(value, (int, float)):
        raw = int(value)
        return raw if raw > 10_000_000_000 else raw * 1000
    text = str(value or "").strip()
    if not text:
        return 0
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return int(datetime.fromisoformat(text).timestamp() * 1000)
    except Exception:
        return 0


def _empty_shadow_source_payload(source_name: str) -> dict[str, Any]:
    if source_name == "movers":
        return {"generated_at": 0, "count": 0, "movers": []}
    if source_name == "board_rankings":
        return {"matches": [], "scanned_at_utc": "", "candidate_count": 0}
    return {"matches": [], "scanned_at_utc": "", "match_count": 0}


def _sanitize_shadow_source_row(row: dict[str, Any]) -> dict[str, Any]:
    sanitized = copy.deepcopy(row)
    for field in SHADOW_TRANSIENT_SOURCE_FIELDS:
        sanitized.pop(field, None)
    return sanitized


def _sanitize_shadow_source_payload(source_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    default_payload = _empty_shadow_source_payload(source_name)
    if not isinstance(payload, dict):
        return default_payload
    sanitized = copy.deepcopy(payload)
    collection_key = "movers" if source_name == "movers" else "matches"
    rows = payload.get(collection_key)
    sanitized_rows = [_sanitize_shadow_source_row(row) for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    sanitized[collection_key] = sanitized_rows
    if source_name == "movers":
        sanitized["generated_at"] = safe_int(sanitized.get("generated_at"))
        sanitized["count"] = safe_int(sanitized.get("count")) or len(sanitized_rows)
    elif source_name == "board_rankings":
        sanitized["scanned_at_utc"] = str(sanitized.get("scanned_at_utc") or "")
        sanitized["candidate_count"] = safe_int(sanitized.get("candidate_count")) or len(sanitized_rows)
    else:
        sanitized["scanned_at_utc"] = str(sanitized.get("scanned_at_utc") or "")
        sanitized["match_count"] = safe_int(sanitized.get("match_count")) or len(sanitized_rows)
    return {**default_payload, **sanitized, collection_key: sanitized_rows}


def _shadow_source_row_identity(source_name: str, row: dict[str, Any]) -> tuple[Any, ...]:
    token = str(row.get("token_address") or row.get("token") or "").strip().lower()
    pair = str(row.get("pair") or row.get("pool_address") or "").strip().lower()
    if source_name == "promo":
        latest_event = row.get("latest_event") if isinstance(row.get("latest_event"), dict) else {}
        return (source_name, token, pair, str(latest_event.get("event_time") or row.get("latest_event_ts_ms") or ""))
    if source_name == "board_rankings":
        return (source_name, token, pair, str(row.get("report_gate_source") or row.get("timeframe") or ""))
    if source_name == "movers":
        return (source_name, token, pair, safe_int(row.get("latest_event_ts_ms")), safe_float(row.get("one_minute_diff_pct")))
    return (source_name, token, pair, str(row.get("report_gate_source") or ""))


def _shadow_sources_from_board(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    sources = {source_name: _empty_shadow_source_payload(source_name) for source_name in SHADOW_SOURCE_NAMES}
    board = payload.get("board")
    if not isinstance(board, list):
        return sources
    board_source_aliases = {
        "promo": "promo",
        "ignition": "ignition",
        "board_rank": "board_rankings",
        "board_rankings": "board_rankings",
        "movers": "movers",
    }
    seen: dict[str, set[tuple[Any, ...]]] = {source_name: set() for source_name in SHADOW_SOURCE_NAMES}
    shadow_ts = safe_int(payload.get("last_refresh_at") or payload.get("scan_started_at") or time.time())
    scanned_at_utc = datetime.fromtimestamp(shadow_ts, UTC).isoformat(timespec="seconds") if shadow_ts > 0 else iso_now()
    for board_row in board:
        if not isinstance(board_row, dict):
            continue
        source_rows = board_row.get("source_rows")
        if not isinstance(source_rows, dict):
            continue
        for source_key, raw_source_row in source_rows.items():
            source_name = board_source_aliases.get(str(source_key or "").strip())
            if source_name is None or not isinstance(raw_source_row, dict):
                continue
            sanitized_row = _sanitize_shadow_source_row(raw_source_row)
            identity = _shadow_source_row_identity(source_name, sanitized_row)
            if identity in seen[source_name]:
                continue
            seen[source_name].add(identity)
            collection_key = "movers" if source_name == "movers" else "matches"
            sources[source_name][collection_key].append(sanitized_row)
    for source_name in ("promo", "ignition", "board_rankings"):
        sources[source_name]["scanned_at_utc"] = scanned_at_utc
    sources["promo"]["match_count"] = len(sources["promo"]["matches"])
    sources["ignition"]["match_count"] = len(sources["ignition"]["matches"])
    sources["board_rankings"]["candidate_count"] = len(sources["board_rankings"]["matches"])
    sources["movers"]["generated_at"] = shadow_ts
    sources["movers"]["count"] = len(sources["movers"]["movers"])
    return sources


def _shadow_sources_from_upstream_payload(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rebuilt_sources = _shadow_sources_from_board(payload)
    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, dict):
        return rebuilt_sources
    sources: dict[str, dict[str, Any]] = {}
    for source_name in SHADOW_SOURCE_NAMES:
        raw_payload = raw_sources.get(source_name)
        if isinstance(raw_payload, dict):
            sources[source_name] = _sanitize_shadow_source_payload(source_name, raw_payload)
        else:
            sources[source_name] = rebuilt_sources[source_name]
    return sources


def _shadow_upstream_warnings(payload: dict[str, Any]) -> list[str]:
    if not isinstance(payload, dict):
        return ["upstream_live:invalid_payload"]
    warnings: list[str] = []
    upstream_status = str(payload.get("runtime_status") or "").strip()
    upstream_error = str(payload.get("last_error") or "").strip()
    if payload.get("ok") is False:
        warnings.append("upstream_live:not_ok")
    if upstream_status in {"degraded", "error"}:
        warnings.append(f"upstream_live:{upstream_status}{f': {upstream_error}' if upstream_error else ''}")
    return warnings


def extract_token_address(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    for pattern in (TOKEN_FROM_DEBOT_RE, TOKEN_FROM_DEX_RE, TOKEN_RE):
        match = pattern.search(text)
        if match:
            value = match.group(1) if match.lastindex else match.group(0)
            return str(value).lower()
    return ""


def compact_report_excerpt(markdown: str) -> str:
    lines = [line.strip() for line in str(markdown or "").splitlines() if line.strip()]
    return " ".join(lines[:6])[:320]


def parse_agent_alert_decision(markdown: str) -> dict[str, str]:
    alert_line = ""
    for raw_line in str(markdown or "").splitlines():
        line = raw_line.strip()
        if line.startswith("ALERT:"):
            alert_line = line
            break
    if not alert_line:
        return {}

    head, *parts = alert_line.split("|")
    decision_text = head.split(":", 1)[1].strip() if ":" in head else ""
    decision = decision_text.split()[0].strip().upper() if decision_text else ""
    if decision not in {"ENTER_SMALL", "WATCH", "AVOID"}:
        return {}

    parsed = {"agent_decision": decision}
    field_names = {
        "情绪触发点": "agent_narrative_trigger",
        "传播路径": "agent_distribution_path",
        "交易动作": "agent_trade_action",
    }
    for part in parts:
        if "=" not in part:
            continue
        label, value = part.split("=", 1)
        key = field_names.get(label.strip())
        if key:
            parsed[key] = value.strip()
    return parsed


def apply_agent_alert_decision(state: ReportState, markdown: str, parsed: dict[str, str] | None = None) -> None:
    fields = parsed if parsed is not None else parse_agent_alert_decision(markdown)
    if not fields:
        return
    for key in ("agent_decision", "agent_narrative_trigger", "agent_distribution_path", "agent_trade_action"):
        setattr(state, key, fields.get(key, ""))


def report_gate_hits(row: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for value in row.get("report_gate_hits") or []:
        gate = str(value or "").strip()
        if gate and gate not in seen:
            seen.append(gate)
    primary_gate = str(row.get("report_gate_source") or "").strip()
    if primary_gate and primary_gate not in seen:
        seen.append(primary_gate)
    return seen


def row_is_alert_eligible(row: dict[str, Any]) -> bool:
    if "alert_eligible" in row:
        return bool(row.get("alert_eligible"))
    return bool(row.get("report_eligible"))


def row_is_report_dispatch_eligible(row: dict[str, Any]) -> bool:
    if not row_is_alert_eligible(row):
        return False
    action = str(row.get("alert_action") or "").strip()
    gates = set(report_gate_hits(row))
    if action in FORMAL_ALERT_DETECTORS or gates.intersection(FORMAL_ALERT_DETECTORS):
        return True
    early_watch = {"PRE_HOLDER_GOLD_WATCH", "UNKNOWN_HOLDER_GOLD_WATCH"}
    return action in early_watch or bool(gates.intersection(early_watch))


def row_is_formal_alert_eligible(row: dict[str, Any]) -> bool:
    action = str(row.get("alert_action") or "").strip()
    gates = report_gate_hits(row)
    formal = set(FORMAL_ALERT_DETECTORS)
    return row_is_alert_eligible(row) and (action in formal or any(gate in formal for gate in gates))


def row_is_late_gold_watch_promotable_near_miss(row: dict[str, Any]) -> bool:
    return (
        str(row.get("alert_action") or "").strip() == "LATE_GOLD_WATCH"
        or str(row.get("report_gate_source") or "").strip() == "LATE_GOLD_WATCH"
    )


def strategy_provenance_payload(
    row: dict[str, Any],
    *,
    candidate_class: str,
    decision_path: str,
    adjudicator_result: str = "not_run",
    adjudicator_failure_reason: str = "",
) -> dict[str, Any]:
    return {
        "strategy_experiment_id": str(
            row.get("strategy_experiment_id")
            or os.environ.get("DEXSCREEN_STRATEGY_EXPERIMENT_ID")
            or DEFAULT_STRATEGY_EXPERIMENT_ID
        ),
        "strategy_branch": str(
            row.get("strategy_branch")
            or os.environ.get("DEXSCREEN_STRATEGY_BRANCH")
            or DEFAULT_STRATEGY_BRANCH
        ),
        "adjudicator_mode": str(
            row.get("adjudicator_mode")
            or os.environ.get("DEXSCREEN_ADJUDICATOR_MODE")
            or DEFAULT_ADJUDICATOR_MODE
        ),
        "decision_path": str(row.get("decision_path") or decision_path),
        "adjudicator_result": str(row.get("adjudicator_result") or adjudicator_result),
        "adjudicator_failure_reason": str(row.get("adjudicator_failure_reason") or adjudicator_failure_reason),
        "candidate_class": str(row.get("candidate_class") or candidate_class),
    }


def report_priority_tuple(row: dict[str, Any]) -> tuple[Any, ...]:
    eligibility_order = 0 if row_is_alert_eligible(row) else 1
    gate_hits = report_gate_hits(row)
    has_fast_mover_hit = "dex_mover_1m" in gate_hits
    return (
        eligibility_order,
        0 if has_fast_mover_hit else 1,
        -len(gate_hits),
        *kol_priority_tuple(row),
        -safe_float(row.get("m5_change_pct")),
        -safe_int(row.get("m5_buys")),
        -safe_float(row.get("liquidity_usd")),
        -safe_float(row.get("market_cap_usd")),
        -safe_int(row.get("latest_event_ts_ms")),
    )


def candidate_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return report_priority_tuple(row)


def add_initial_capture_fields(row: dict[str, Any], trigger_snapshot: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(row)
    trigger = trigger_snapshot or {}
    if not row_is_alert_eligible(trigger):
        return payload
    payload["initial_m5_change_pct"] = safe_float(trigger.get("m5_change_pct"))
    payload["initial_m5_buys"] = safe_int(trigger.get("m5_buys"))
    payload["initial_liquidity_usd"] = safe_float(trigger.get("liquidity_usd"))
    payload["initial_market_cap_usd"] = safe_float(trigger.get("market_cap_usd"))
    payload["initial_capture_time"] = trigger.get("latest_event_time") or ""
    payload["initial_report_gate_source"] = str(trigger.get("report_gate_source") or "")
    payload["initial_source_tags"] = list(trigger.get("source_tags") or [])
    return payload


def row_passes_fast_mover_gate(row: dict[str, Any]) -> bool:
    diff_1m = safe_float(row.get("one_minute_diff_pct"))
    if diff_1m < DEFAULT_FAST_MOVER_MIN_1M_DIFF:
        return False
    if safe_float(row.get("m5_change_pct")) < DEFAULT_FAST_MOVER_MIN_M5_CHANGE:
        return False
    if safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) < DEFAULT_FAST_MOVER_MIN_M5_BUYS:
        return False
    if safe_float(row.get("liquidity_usd")) < DEFAULT_FAST_MOVER_MIN_LIQUIDITY:
        return False
    if safe_float(row.get("market_cap_usd")) < DEFAULT_FAST_MOVER_MIN_MARKET_CAP:
        return False
    has_wallet_signal = (
        safe_int(row.get("kol_hold_count")) >= DEFAULT_FAST_MOVER_MIN_KOL_HOLDERS
        or safe_int(row.get("kols")) >= DEFAULT_FAST_MOVER_MIN_KOLS
        or safe_int(row.get("smart_wallet_count")) > 0
    )
    return diff_1m >= DEFAULT_FAST_MOVER_STRONG_1M_DIFF or has_wallet_signal


def fast_mover_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "one_minute_diff_pct_min": DEFAULT_FAST_MOVER_MIN_1M_DIFF,
        "one_minute_diff_pct_strong": DEFAULT_FAST_MOVER_STRONG_1M_DIFF,
        "m5_change_pct_min": DEFAULT_FAST_MOVER_MIN_M5_CHANGE,
        "m5_buys_min": DEFAULT_FAST_MOVER_MIN_M5_BUYS,
        "market_cap_usd_min": DEFAULT_FAST_MOVER_MIN_MARKET_CAP,
        "liquidity_usd_min": DEFAULT_FAST_MOVER_MIN_LIQUIDITY,
        "kols_min": DEFAULT_FAST_MOVER_MIN_KOLS,
        "kol_hold_count_min": DEFAULT_FAST_MOVER_MIN_KOL_HOLDERS,
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_kols": safe_int(row.get("kols")),
        "observed_kol_hold_count": safe_int(row.get("kol_hold_count")),
        "observed_smart_wallet_count": safe_int(row.get("smart_wallet_count")),
    }


def precision_ignition_gate_settings() -> dict[str, Any]:
    return {
        "gate_logic": "m5_or_one_minute_diff",
        "liquidity_usd_min": DEFAULT_PRECISION_IGNITION_MIN_LIQUIDITY,
        "market_cap_usd_max": DEFAULT_PRECISION_IGNITION_MAX_MARKET_CAP,
        "m5_change_pct_min": DEFAULT_PRECISION_IGNITION_MIN_M5_CHANGE,
        "one_minute_diff_pct_min": DEFAULT_PRECISION_IGNITION_MIN_1M_DIFF,
        "m5_buys_min": DEFAULT_PRECISION_IGNITION_MIN_M5_BUYS,
        "kols_min": DEFAULT_PRECISION_IGNITION_MIN_KOLS,
    }


def row_passes_precision_ignition_gate(row: dict[str, Any]) -> bool:
    return (
        safe_float(row.get("liquidity_usd")) >= DEFAULT_PRECISION_IGNITION_MIN_LIQUIDITY
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_PRECISION_IGNITION_MAX_MARKET_CAP
        and (
            safe_float(row.get("m5_change_pct")) >= DEFAULT_PRECISION_IGNITION_MIN_M5_CHANGE
            or safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_PRECISION_IGNITION_MIN_1M_DIFF
        )
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_PRECISION_IGNITION_MIN_M5_BUYS
        and safe_int(row.get("kols")) >= DEFAULT_PRECISION_IGNITION_MIN_KOLS
    )


def precision_ignition_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **precision_ignition_gate_settings(),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_kols": safe_int(row.get("kols")),
    }


def precision_capture_ignition_gate_settings() -> dict[str, Any]:
    return {
        "gate_logic": "low_mc_buy_pressure_capture",
        "liquidity_usd_min": DEFAULT_PRECISION_CAPTURE_MIN_LIQUIDITY,
        "market_cap_usd_max": DEFAULT_PRECISION_CAPTURE_MAX_MARKET_CAP,
        "m5_change_pct_min": DEFAULT_PRECISION_CAPTURE_MIN_M5_CHANGE,
        "m5_change_pct_max_exclusive": DEFAULT_PRECISION_CAPTURE_MAX_M5_CHANGE,
        "m5_buys_min": DEFAULT_PRECISION_CAPTURE_MIN_M5_BUYS,
        "kols_min": DEFAULT_PRECISION_CAPTURE_MIN_KOLS,
    }


def row_passes_precision_capture_ignition_gate(row: dict[str, Any]) -> bool:
    m5_change_pct = safe_float(row.get("m5_change_pct"))
    return (
        not row_passes_precision_ignition_gate(row)
        and safe_float(row.get("liquidity_usd")) >= DEFAULT_PRECISION_CAPTURE_MIN_LIQUIDITY
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_PRECISION_CAPTURE_MAX_MARKET_CAP
        and m5_change_pct >= DEFAULT_PRECISION_CAPTURE_MIN_M5_CHANGE
        and m5_change_pct < DEFAULT_PRECISION_CAPTURE_MAX_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_PRECISION_CAPTURE_MIN_M5_BUYS
        and safe_int(row.get("kols")) >= DEFAULT_PRECISION_CAPTURE_MIN_KOLS
    )


def precision_capture_ignition_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **precision_capture_ignition_gate_settings(),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_kols": safe_int(row.get("kols")),
    }


def enter_100_gate_settings() -> dict[str, Any]:
    return {
        "gate_logic": "dex_ignition_or_rank_low_mc_or_high_m5_holder_expansion_or_pre100_social_momentum",
        "source_required": "dex_ignition_or_dex_rank",
        "liquidity_usd_min": DEFAULT_ENTER_100_MIN_LIQUIDITY,
        "market_cap_usd_max": DEFAULT_ENTER_100_MAX_MARKET_CAP,
        "one_minute_diff_pct_min": DEFAULT_ENTER_100_MIN_1M_DIFF,
        "m5_change_pct_min": DEFAULT_ENTER_100_MIN_M5_CHANGE,
        "m5_buys_min": DEFAULT_ENTER_100_MIN_M5_BUYS,
        "expansion_market_cap_usd_max": DEFAULT_ENTER_100_EXPANSION_MAX_MARKET_CAP,
        "expansion_unconfirmed_market_cap_usd_max": DEFAULT_ENTER_100_EXPANSION_UNCONFIRMED_MAX_MARKET_CAP,
        "expansion_m5_change_pct_min": DEFAULT_ENTER_100_EXPANSION_MIN_M5_CHANGE,
        "expansion_m5_buys_min": DEFAULT_ENTER_100_EXPANSION_MIN_M5_BUYS,
        "expansion_confirm_one_minute_diff_pct_min": DEFAULT_ENTER_100_EXPANSION_MIN_CONFIRM_1M_DIFF,
        "strong_1m_low_mc_market_cap_usd_max": DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MAX_MARKET_CAP,
        "strong_1m_low_mc_one_minute_diff_pct_min": DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_1M_DIFF,
        "strong_1m_low_mc_m5_change_pct_min": DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_CHANGE,
        "strong_1m_low_mc_m5_buys_min": DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_BUYS,
        "pre100k_market_cap_usd_max": DEFAULT_ENTER_100_PRE100K_MAX_MARKET_CAP,
        "pre100k_m5_change_pct_min": DEFAULT_ENTER_100_PRE100K_MIN_M5_CHANGE,
        "pre100k_m5_buys_min": DEFAULT_ENTER_100_PRE100K_MIN_M5_BUYS,
        "broad_momentum_confirm_one_minute_diff_pct_min": DEFAULT_ENTER_100_BROAD_MOMENTUM_MIN_CONFIRM_1M_DIFF,
        "broad_momentum_confirm_kols_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOLS,
        "broad_momentum_confirm_kol_hold_count_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOL_HOLDERS,
        "social_pre100k_market_cap_usd_max": DEFAULT_ENTER_100_SOCIAL_PRE100K_MAX_MARKET_CAP,
        "social_pre100k_m5_change_pct_min": DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_CHANGE,
        "social_pre100k_m5_buys_min": DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_BUYS,
        "social_pre100k_one_minute_diff_pct_min": DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_1M_DIFF,
        "social_pre100k_kols_min": DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_KOLS,
        "pre100_h1_low_mc_market_cap_usd_max": DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MAX_MARKET_CAP,
        "pre100_h1_low_mc_h1_change_pct_min": DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_H1_CHANGE,
        "pre100_h1_low_mc_m5_buys_min": DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_M5_BUYS,
        "near_100_h1_midcap_market_cap_usd_max": DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MAX_MARKET_CAP,
        "near_100_h1_midcap_h1_change_pct_min": DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_H1_CHANGE,
        "near_100_h1_midcap_m5_change_pct_min": DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_CHANGE,
        "near_100_h1_midcap_m5_buys_min": DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_BUYS,
        "low_mc_social_buy_pressure_market_cap_usd_max": DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MAX_MARKET_CAP,
        "low_mc_social_buy_pressure_m5_change_pct_min": DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_CHANGE,
        "low_mc_social_buy_pressure_m5_buys_min": DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_BUYS,
        "low_mc_holder_buy_pressure_market_cap_usd_max": DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MAX_MARKET_CAP,
        "low_mc_holder_buy_pressure_m5_change_pct_min": DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_CHANGE,
        "low_mc_holder_buy_pressure_m5_buys_min": DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_BUYS,
        "high_social_near_100_midcap_market_cap_usd_max": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MAX_MARKET_CAP,
        "high_social_near_100_midcap_h1_change_pct_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_H1_CHANGE,
        "high_social_near_100_midcap_m5_change_pct_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_CHANGE,
        "high_social_near_100_midcap_m5_buys_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_BUYS,
        "high_social_near_100_midcap_kols_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOLS,
        "high_social_near_100_midcap_kol_hold_count_min": DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOL_HOLDERS,
        "low_midcap_h1_buy_pressure_market_cap_usd_max": DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MAX_MARKET_CAP,
        "low_midcap_h1_buy_pressure_h1_change_pct_min": DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_H1_CHANGE,
        "low_midcap_h1_buy_pressure_m5_buys_min": DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_M5_BUYS,
        "pre100k_h1_change_pct_min": DEFAULT_ENTER_100_PRE100K_MIN_H1_CHANGE,
        "pre100k_h1_m5_buys_min": DEFAULT_ENTER_100_PRE100K_H1_MIN_M5_BUYS,
        "pre100k_h6_change_pct_min": DEFAULT_ENTER_100_PRE100K_MIN_H6_CHANGE,
        "pre100k_h6_m5_buys_min": DEFAULT_ENTER_100_PRE100K_H6_MIN_M5_BUYS,
        "ignition_only_sub100k_h6_bridge_market_cap_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_MARKET_CAP,
        "ignition_only_sub100k_h6_bridge_market_cap_usd_max_exclusive": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_MARKET_CAP,
        "ignition_only_sub100k_h6_bridge_liquidity_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_LIQUIDITY,
        "ignition_only_sub100k_h6_bridge_holder_count_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_HOLDERS,
        "ignition_only_sub100k_h6_bridge_m5_buys_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_BUYS,
        "ignition_only_sub100k_h6_bridge_m5_change_pct_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_CHANGE,
        "ignition_only_sub100k_h6_bridge_h6_change_pct_min": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_H6_CHANGE,
        "ignition_only_sub100k_h6_bridge_one_minute_diff_pct_max": DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_1M_DIFF,
        "ignition_only_slow_h6_bridge_market_cap_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_MARKET_CAP,
        "ignition_only_slow_h6_bridge_market_cap_usd_max_exclusive": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_MARKET_CAP,
        "ignition_only_slow_h6_bridge_liquidity_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_LIQUIDITY,
        "ignition_only_slow_h6_bridge_holder_count_min": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_HOLDERS,
        "ignition_only_slow_h6_bridge_m5_buys_min": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_M5_BUYS,
        "ignition_only_slow_h6_bridge_m5_change_pct_max": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_M5_CHANGE,
        "ignition_only_slow_h6_bridge_h6_change_pct_min": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_H6_CHANGE,
        "ignition_only_slow_h6_bridge_one_minute_diff_pct_max": DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_1M_DIFF,
        "ignition_only_low_midcap_slow_h6_bridge_market_cap_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_MARKET_CAP,
        "ignition_only_low_midcap_slow_h6_bridge_market_cap_usd_max_exclusive": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_MARKET_CAP,
        "ignition_only_low_midcap_slow_h6_bridge_liquidity_usd_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_LIQUIDITY,
        "ignition_only_low_midcap_slow_h6_bridge_holder_count_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_HOLDERS,
        "ignition_only_low_midcap_slow_h6_bridge_m5_buys_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_M5_BUYS,
        "ignition_only_low_midcap_slow_h6_bridge_m5_change_pct_max": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_M5_CHANGE,
        "ignition_only_low_midcap_slow_h6_bridge_h1_change_pct_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H1_CHANGE,
        "ignition_only_low_midcap_slow_h6_bridge_h6_change_pct_min": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H6_CHANGE,
        "ignition_only_low_midcap_slow_h6_bridge_one_minute_diff_pct_max": DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_1M_DIFF,
        **enter_100_continuation_gate_settings(),
        "early_low_mc_market_cap_usd_max": DEFAULT_ENTER_100_EARLY_LOW_MC_MAX_MARKET_CAP,
        "early_low_mc_m5_change_pct_min": DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_CHANGE,
        "early_low_mc_m5_buys_min": DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_BUYS,
        "early_low_mc_kols_min": DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_KOLS,
        "pre_holder_gold_watch_market_cap_usd_max": DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP,
        "pre_holder_gold_watch_change_pct_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE,
        "pre_holder_gold_watch_m5_buys_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS,
        "gold_dog_holder_count_min_exclusive": DEFAULT_GOLD_DOG_MIN_HOLDERS,
    }


def _row_has_gate(row: dict[str, Any], gate: str) -> bool:
    gate_name = str(gate or "").strip()
    return gate_name in report_gate_hits(row) or gate_name in set(str(tag or "").strip() for tag in (row.get("source_tags") or []))


def _row_has_gold_dog_holder_count(row: dict[str, Any]) -> bool:
    return row.get("holder_count") not in (None, "") and safe_int(row.get("holder_count")) > DEFAULT_GOLD_DOG_MIN_HOLDERS


def _row_has_enter_100_source(row: dict[str, Any]) -> bool:
    gates = report_gate_hits(row)
    return "dex_ignition" in gates or any(gate.startswith("dex_rank_") for gate in gates)


def _row_has_only_gate(row: dict[str, Any], gate: str) -> bool:
    gates = {
        str(value or "").strip()
        for value in report_gate_hits(row)
        if str(value or "").strip() != "ENTER_100"
    }
    return gates == {str(gate or "").strip()}


def _row_already_reached_100pct_change(row: dict[str, Any]) -> bool:
    return max(
        safe_float(row.get("m5_change_pct")),
        safe_float(row.get("h1_change_pct")),
        safe_float(row.get("h6_change_pct")),
    ) >= DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE


def _row_passes_enter_100_common_gate(row: dict[str, Any]) -> bool:
    return (
        _row_has_enter_100_source(row)
        and safe_float(row.get("liquidity_usd")) >= DEFAULT_ENTER_100_MIN_LIQUIDITY
        and _row_has_gold_dog_holder_count(row)
        and not _row_already_reached_100pct_change(row)
    )


def _row_passes_enter_100_low_mc_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_MAX_MARKET_CAP
        and safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_ENTER_100_MIN_1M_DIFF
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_MIN_M5_BUYS
    )


def _row_passes_enter_100_early_low_mc_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_EARLY_LOW_MC_MAX_MARKET_CAP
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_M5_BUYS
        and safe_int(row.get("kols")) >= DEFAULT_ENTER_100_EARLY_LOW_MC_MIN_KOLS
    )


def _row_passes_enter_100_high_m5_expansion_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_EXPANSION_MAX_MARKET_CAP
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_EXPANSION_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_EXPANSION_MIN_M5_BUYS
        and _row_has_high_m5_midcap_confirmation(row)
    )


def _row_has_high_m5_midcap_confirmation(row: dict[str, Any]) -> bool:
    return (
        safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_EXPANSION_UNCONFIRMED_MAX_MARKET_CAP
        or safe_int(row.get("kols")) > 0
        or safe_int(row.get("kol_hold_count")) > 0
        or _row_has_gate(row, "dex_mover_1m")
        or safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_ENTER_100_EXPANSION_MIN_CONFIRM_1M_DIFF
    )


def _row_has_social_confirmation(row: dict[str, Any]) -> bool:
    return safe_int(row.get("kols")) > 0 or safe_int(row.get("kol_hold_count")) > 0


def _row_has_high_social_confirmation(row: dict[str, Any]) -> bool:
    return (
        safe_int(row.get("kols")) >= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOLS
        or safe_int(row.get("kol_hold_count")) >= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_KOL_HOLDERS
    )


def _row_has_broad_momentum_confirmation(row: dict[str, Any]) -> bool:
    return (
        safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_ENTER_100_BROAD_MOMENTUM_MIN_CONFIRM_1M_DIFF
        or _row_has_high_social_confirmation(row)
    )


def _row_passes_enter_100_strong_1m_low_mc_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MAX_MARKET_CAP
        and safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_1M_DIFF
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_STRONG_1M_LOW_MC_MIN_M5_BUYS
        and (_row_has_gate(row, "dex_mover_1m") or safe_int(row.get("kol_hold_count")) > 0)
    )


def _row_passes_enter_100_pre100k_m5_gate(row: dict[str, Any]) -> bool:
    m5_change_pct = safe_float(row.get("m5_change_pct"))
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_PRE100K_MAX_MARKET_CAP
        and m5_change_pct >= DEFAULT_ENTER_100_PRE100K_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_PRE100K_MIN_M5_BUYS
        and _row_has_broad_momentum_confirmation(row)
        and (m5_change_pct < DEFAULT_ENTER_100_EXPANSION_MIN_M5_CHANGE or _row_has_high_m5_midcap_confirmation(row))
    )


def _row_passes_enter_100_social_pre100k_m5_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_SOCIAL_PRE100K_MAX_MARKET_CAP
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_M5_BUYS
        and safe_float(row.get("one_minute_diff_pct")) >= DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_1M_DIFF
        and (
            safe_int(row.get("kols")) >= DEFAULT_ENTER_100_SOCIAL_PRE100K_MIN_KOLS
            or safe_int(row.get("kol_hold_count")) > 0
        )
    )


def _row_passes_enter_100_pre100_h1_low_mc_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MAX_MARKET_CAP
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_H1_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_PRE100_H1_LOW_MC_MIN_M5_BUYS
        and _row_has_broad_momentum_confirmation(row)
    )


def _row_passes_enter_100_near_100_h1_midcap_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MAX_MARKET_CAP
        and (_row_has_gate(row, "dex_rank_h1") or _row_has_gate(row, "dex_mover_1m"))
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_H1_CHANGE
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_NEAR_100_H1_MIDCAP_MIN_M5_BUYS
        and _row_has_broad_momentum_confirmation(row)
    )


def _row_passes_enter_100_low_mc_social_buy_pressure_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MAX_MARKET_CAP
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_LOW_MC_SOCIAL_BUY_PRESSURE_MIN_M5_BUYS
        and _row_has_social_confirmation(row)
    )


def _row_passes_enter_100_low_mc_holder_buy_pressure_gate(row: dict[str, Any]) -> bool:
    market_cap = safe_float(row.get("market_cap_usd"))
    return (
        _row_passes_enter_100_common_gate(row)
        and market_cap > DEFAULT_ENTER_100_MAX_MARKET_CAP
        and market_cap <= DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MAX_MARKET_CAP
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_LOW_MC_HOLDER_BUY_PRESSURE_MIN_M5_BUYS
    )


def _row_passes_enter_100_high_social_near_100_midcap_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MAX_MARKET_CAP
        and (_row_has_gate(row, "dex_ignition") or _row_has_gate(row, "dex_rank_h1") or _row_has_gate(row, "dex_mover_1m"))
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_H1_CHANGE
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_HIGH_SOCIAL_NEAR_100_MIDCAP_MIN_M5_BUYS
        and _row_has_high_social_confirmation(row)
    )


def _row_passes_enter_100_low_midcap_h1_buy_pressure_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) > DEFAULT_ENTER_100_MAX_MARKET_CAP
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MAX_MARKET_CAP
        and (_row_has_gate(row, "dex_ignition") or _row_has_gate(row, "dex_rank_h1") or _row_has_gate(row, "dex_mover_1m"))
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_H1_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_LOW_MIDCAP_H1_BUY_PRESSURE_MIN_M5_BUYS
    )


def _row_passes_enter_100_pre100k_h1_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_PRE100K_MAX_MARKET_CAP
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_PRE100K_MIN_H1_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_PRE100K_H1_MIN_M5_BUYS
        and _row_has_broad_momentum_confirmation(row)
    )


def _row_passes_enter_100_pre100k_h6_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_common_gate(row)
        and safe_float(row.get("market_cap_usd")) <= DEFAULT_ENTER_100_PRE100K_MAX_MARKET_CAP
        and safe_float(row.get("h6_change_pct")) >= DEFAULT_ENTER_100_PRE100K_MIN_H6_CHANGE
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_PRE100K_H6_MIN_M5_BUYS
        and _row_has_broad_momentum_confirmation(row)
    )


def _row_passes_enter_100_ignition_only_sub100k_h6_bridge_gate(row: dict[str, Any]) -> bool:
    market_cap = safe_float(row.get("market_cap_usd"))
    return (
        _row_passes_enter_100_common_gate(row)
        and _row_has_only_gate(row, "dex_ignition")
        and DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_MARKET_CAP
        <= market_cap
        < DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_MARKET_CAP
        and safe_float(row.get("liquidity_usd")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_LIQUIDITY
        and safe_int(row.get("holder_count")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_HOLDERS
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_BUYS
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_M5_CHANGE
        and safe_float(row.get("h6_change_pct")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MIN_H6_CHANGE
        and safe_float(row.get("h6_change_pct")) >= safe_float(row.get("h1_change_pct"))
        and safe_float(row.get("one_minute_diff_pct")) <= DEFAULT_ENTER_100_IGNITION_ONLY_SUB100K_H6_BRIDGE_MAX_1M_DIFF
    )


def _row_passes_enter_100_ignition_only_slow_h6_bridge_gate(row: dict[str, Any]) -> bool:
    market_cap = safe_float(row.get("market_cap_usd"))
    m5_change = safe_float(row.get("m5_change_pct"))
    return (
        _row_passes_enter_100_common_gate(row)
        and _row_has_only_gate(row, "dex_ignition")
        and DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_MARKET_CAP
        <= market_cap
        < DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_MARKET_CAP
        and safe_float(row.get("liquidity_usd")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_LIQUIDITY
        and safe_int(row.get("holder_count")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_HOLDERS
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_M5_BUYS
        and 0.0 <= m5_change <= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_M5_CHANGE
        and safe_float(row.get("h6_change_pct")) >= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MIN_H6_CHANGE
        and safe_float(row.get("one_minute_diff_pct")) <= DEFAULT_ENTER_100_IGNITION_ONLY_SLOW_H6_BRIDGE_MAX_1M_DIFF
    )


def _row_passes_enter_100_ignition_only_low_midcap_slow_h6_bridge_gate(row: dict[str, Any]) -> bool:
    market_cap = safe_float(row.get("market_cap_usd"))
    m5_change = safe_float(row.get("m5_change_pct"))
    return (
        _row_passes_enter_100_common_gate(row)
        and _row_has_only_gate(row, "dex_ignition")
        and DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_MARKET_CAP
        <= market_cap
        < DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_MARKET_CAP
        and safe_float(row.get("liquidity_usd")) >= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_LIQUIDITY
        and safe_int(row.get("holder_count")) >= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_HOLDERS
        and safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) >= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_M5_BUYS
        and 0.0 <= m5_change <= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_M5_CHANGE
        and safe_float(row.get("h1_change_pct")) >= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H1_CHANGE
        and safe_float(row.get("h6_change_pct")) >= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MIN_H6_CHANGE
        and safe_float(row.get("h6_change_pct")) >= safe_float(row.get("h1_change_pct"))
        and safe_float(row.get("one_minute_diff_pct")) <= DEFAULT_ENTER_100_IGNITION_ONLY_LOW_MIDCAP_SLOW_H6_BRIDGE_MAX_1M_DIFF
    )


def row_passes_enter_100_gate(row: dict[str, Any]) -> bool:
    return (
        _row_passes_enter_100_low_mc_gate(row)
        or _row_passes_enter_100_early_low_mc_gate(row)
        or _row_passes_enter_100_high_m5_expansion_gate(row)
        or _row_passes_enter_100_strong_1m_low_mc_gate(row)
        or _row_passes_enter_100_social_pre100k_m5_gate(row)
        or _row_passes_enter_100_pre100_h1_low_mc_gate(row)
        or _row_passes_enter_100_near_100_h1_midcap_gate(row)
        or _row_passes_enter_100_low_mc_social_buy_pressure_gate(row)
        or _row_passes_enter_100_low_mc_holder_buy_pressure_gate(row)
        or _row_passes_enter_100_high_social_near_100_midcap_gate(row)
        or _row_passes_enter_100_low_midcap_h1_buy_pressure_gate(row)
        or _row_passes_enter_100_pre100k_m5_gate(row)
        or _row_passes_enter_100_pre100k_h1_gate(row)
        or _row_passes_enter_100_pre100k_h6_gate(row)
        or _row_passes_enter_100_ignition_only_sub100k_h6_bridge_gate(row)
        or _row_passes_enter_100_ignition_only_slow_h6_bridge_gate(row)
        or _row_passes_enter_100_ignition_only_low_midcap_slow_h6_bridge_gate(row)
        or row_passes_enter_100_continuation_gate(row)
    )


def enter_100_blockers(row: dict[str, Any]) -> list[str]:
    if row_passes_enter_100_gate(row):
        return []

    blockers: list[str] = []
    if not _row_has_enter_100_source(row):
        blockers.append("missing_dex_ignition_or_rank")
    if safe_float(row.get("liquidity_usd")) < DEFAULT_ENTER_100_MIN_LIQUIDITY:
        blockers.append(f"liquidity_usd_lt_{int(DEFAULT_ENTER_100_MIN_LIQUIDITY)}")
    if row.get("holder_count") in (None, ""):
        blockers.append("holder_count_unknown")
    elif safe_int(row.get("holder_count")) <= DEFAULT_GOLD_DOG_MIN_HOLDERS:
        blockers.append(f"holder_count_lte_{DEFAULT_GOLD_DOG_MIN_HOLDERS}")
    if _row_already_reached_100pct_change(row):
        blockers.append("already_reached_100pct_change")

    m5_change_pct = safe_float(row.get("m5_change_pct"))
    m5_buys = safe_int(row.get("m5_buys") or row.get("tx_buys_m5"))
    if m5_change_pct >= DEFAULT_ENTER_100_EXPANSION_MIN_M5_CHANGE:
        if safe_float(row.get("market_cap_usd")) > DEFAULT_ENTER_100_EXPANSION_MAX_MARKET_CAP:
            blockers.append(f"market_cap_usd_gt_{int(DEFAULT_ENTER_100_EXPANSION_MAX_MARKET_CAP)}")
        if m5_buys < DEFAULT_ENTER_100_EXPANSION_MIN_M5_BUYS:
            blockers.append(f"m5_buys_lt_{DEFAULT_ENTER_100_EXPANSION_MIN_M5_BUYS}")
        if (
            safe_float(row.get("market_cap_usd")) > DEFAULT_ENTER_100_EXPANSION_UNCONFIRMED_MAX_MARKET_CAP
            and not _row_has_high_m5_midcap_confirmation(row)
        ):
            blockers.append("high_m5_midcap_confirmation_missing")
    else:
        if safe_float(row.get("market_cap_usd")) > DEFAULT_ENTER_100_MAX_MARKET_CAP:
            blockers.append(f"market_cap_usd_gt_{int(DEFAULT_ENTER_100_MAX_MARKET_CAP)}")
        if safe_float(row.get("one_minute_diff_pct")) < DEFAULT_ENTER_100_MIN_1M_DIFF:
            blockers.append(f"one_minute_diff_pct_lt_{int(DEFAULT_ENTER_100_MIN_1M_DIFF)}")
        if m5_change_pct < DEFAULT_ENTER_100_MIN_M5_CHANGE:
            blockers.append(f"m5_change_pct_lt_{int(DEFAULT_ENTER_100_MIN_M5_CHANGE)}")
        if m5_buys < DEFAULT_ENTER_100_MIN_M5_BUYS:
            blockers.append(f"m5_buys_lt_{DEFAULT_ENTER_100_MIN_M5_BUYS}")
    return blockers


def enter_100_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    holder_count = row.get("holder_count")
    return {
        **enter_100_gate_settings(),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_holder_count": safe_int(holder_count) if holder_count not in (None, "") else None,
    }


def _row_has_enter_100_evidence(row: dict[str, Any]) -> bool:
    return (
        bool(row.get("token_has_enter_100_alert"))
        or str(row.get("alert_action") or "").strip() == "ENTER_100"
        or str(row.get("alert_detector") or "").strip() == "ENTER_100"
        or "ENTER_100" in report_gate_hits(row)
    )


def late_gold_watch_reason(row: dict[str, Any]) -> str:
    if not _row_has_gold_dog_holder_count(row):
        return ""
    if _row_has_enter_100_evidence(row):
        return ""
    if safe_float(row.get("market_cap_usd")) >= DEFAULT_LATE_GOLD_WATCH_MIN_MARKET_CAP:
        return "holder_gt_100_market_cap_gte_100k_without_enter_100"
    if max(
        safe_float(row.get("m5_change_pct")),
        safe_float(row.get("h1_change_pct")),
        safe_float(row.get("h6_change_pct")),
    ) >= DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE:
        return "holder_gt_100_change_gte_100pct_without_enter_100"
    return ""


def row_is_late_gold_watch_candidate(row: dict[str, Any]) -> bool:
    return bool(late_gold_watch_reason(row))


def pre_holder_gold_watch_reason(row: dict[str, Any]) -> str:
    if row.get("holder_count") in (None, ""):
        return ""
    if safe_int(row.get("holder_count")) > DEFAULT_GOLD_DOG_MIN_HOLDERS:
        return ""
    if not _row_has_enter_100_source(row):
        return ""
    if safe_float(row.get("liquidity_usd")) < DEFAULT_ENTER_100_MIN_LIQUIDITY:
        return ""
    market_cap = safe_float(row.get("market_cap_usd"))
    if market_cap <= 0 or market_cap > DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP:
        return ""
    if _row_max_change_pct(row) < DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE:
        return ""
    if safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) < DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS:
        return ""
    return "pre_holder_strong_momentum_low_mc"


def row_is_pre_holder_gold_watch_candidate(row: dict[str, Any]) -> bool:
    return bool(pre_holder_gold_watch_reason(row))


def unknown_holder_gold_watch_reason(row: dict[str, Any]) -> str:
    if row.get("holder_count") not in (None, ""):
        return ""
    if not _row_has_enter_100_source(row):
        return ""
    if safe_float(row.get("liquidity_usd")) < DEFAULT_ENTER_100_MIN_LIQUIDITY:
        return ""
    market_cap = safe_float(row.get("market_cap_usd"))
    if market_cap <= 0 or market_cap > DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP:
        return ""
    if _row_max_change_pct(row) < DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE:
        return ""
    if safe_int(row.get("m5_buys") or row.get("tx_buys_m5")) < DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS:
        return ""
    return "unknown_holder_strong_momentum_low_mc"


def row_is_unknown_holder_gold_watch_candidate(row: dict[str, Any]) -> bool:
    return bool(unknown_holder_gold_watch_reason(row))


def pre_holder_gold_watch_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    holder_count = row.get("holder_count")
    return {
        "gate_logic": "pre_holder_watch_holder_lte_100_low_mc_strong_momentum",
        "market_cap_usd_max": DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP,
        "change_pct_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE,
        "liquidity_usd_min": DEFAULT_ENTER_100_MIN_LIQUIDITY,
        "m5_buys_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS,
        "gold_dog_holder_count_min_exclusive": DEFAULT_GOLD_DOG_MIN_HOLDERS,
        "pre_holder_reason": pre_holder_gold_watch_reason(row),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_h1_change_pct": safe_float(row.get("h1_change_pct")),
        "observed_h6_change_pct": safe_float(row.get("h6_change_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_holder_count": safe_int(holder_count) if holder_count not in (None, "") else None,
    }


def unknown_holder_gold_watch_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "gate_logic": "unknown_holder_watch_low_mc_strong_momentum_requires_holder_check",
        "market_cap_usd_max": DEFAULT_PRE_HOLDER_GOLD_WATCH_MAX_MARKET_CAP,
        "change_pct_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_CHANGE,
        "liquidity_usd_min": DEFAULT_ENTER_100_MIN_LIQUIDITY,
        "m5_buys_min": DEFAULT_PRE_HOLDER_GOLD_WATCH_MIN_M5_BUYS,
        "gold_dog_holder_count_min_exclusive": DEFAULT_GOLD_DOG_MIN_HOLDERS,
        "unknown_holder_reason": unknown_holder_gold_watch_reason(row),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_h1_change_pct": safe_float(row.get("h1_change_pct")),
        "observed_h6_change_pct": safe_float(row.get("h6_change_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_holder_count": None,
    }


def late_gold_watch_report_gate(row: dict[str, Any]) -> dict[str, Any]:
    holder_count = row.get("holder_count")
    return {
        "gate_logic": "late_gold_watch_holder_gt_100_and_100k_or_100pct_without_enter_100",
        "market_cap_usd_min": DEFAULT_LATE_GOLD_WATCH_MIN_MARKET_CAP,
        "change_pct_min": DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE,
        "gold_dog_holder_count_min_exclusive": DEFAULT_GOLD_DOG_MIN_HOLDERS,
        "late_gold_reason": late_gold_watch_reason(row),
        "observed_market_cap_usd": safe_float(row.get("market_cap_usd")),
        "observed_liquidity_usd": safe_float(row.get("liquidity_usd")),
        "observed_one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "observed_m5_change_pct": safe_float(row.get("m5_change_pct")),
        "observed_h1_change_pct": safe_float(row.get("h1_change_pct")),
        "observed_h6_change_pct": safe_float(row.get("h6_change_pct")),
        "observed_m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
        "observed_holder_count": safe_int(holder_count) if holder_count not in (None, "") else None,
    }


def row_is_strong_m5_shadow_candidate(row: dict[str, Any]) -> bool:
    return (
        _row_has_gate(row, "dex_ignition")
        and not row_passes_enter_100_gate(row)
        and safe_float(row.get("m5_change_pct")) >= DEFAULT_STRONG_M5_SHADOW_MIN_M5_CHANGE
    )


def build_coverage_alerts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        action = str(row.get("forward_audit_action") or "").strip()
        if not action:
            continue
        alerts.append(
            {
                "action": action,
                "reason": str(row.get("forward_audit_reason") or ""),
                "symbol": str(row.get("symbol") or "?"),
                "token_address": str(row.get("token_address") or ""),
                "debot_url": str(row.get("debot_url") or ""),
                "market_cap_usd": safe_float(row.get("market_cap_usd")),
                "liquidity_usd": safe_float(row.get("liquidity_usd")),
                "m5_change_pct": safe_float(row.get("m5_change_pct")),
                "h1_change_pct": safe_float(row.get("h1_change_pct")),
                "h6_change_pct": safe_float(row.get("h6_change_pct")),
                "holder_count": safe_int(row.get("holder_count")) if row.get("holder_count") not in (None, "") else None,
                "report_gate_source": str(row.get("report_gate_source") or ""),
                "report_gate_hits": report_gate_hits(row),
                "enter_100_blockers": enter_100_blockers(row),
            }
        )
    return sorted(alerts, key=lambda item: safe_float(item.get("m5_change_pct")), reverse=True)


def build_gold_like_unalerted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        if row_is_formal_alert_eligible(row):
            continue
        if row_passes_enter_100_gate(row):
            continue
        if _row_has_enter_100_evidence(row):
            continue
        if safe_float(row.get("m5_change_pct")) < DEFAULT_STRONG_M5_SHADOW_MIN_M5_CHANGE:
            continue
        if row.get("holder_count") in (None, "") or safe_int(row.get("holder_count")) <= DEFAULT_GOLD_DOG_MIN_HOLDERS:
            continue
        alerts.append(
            {
                "symbol": str(row.get("symbol") or "?"),
                "token_address": str(row.get("token_address") or ""),
                "debot_url": str(row.get("debot_url") or ""),
                "market_cap_usd": safe_float(row.get("market_cap_usd")),
                "liquidity_usd": safe_float(row.get("liquidity_usd")),
                "m5_change_pct": safe_float(row.get("m5_change_pct")),
                "one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
                "m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
                "holder_count": safe_int(row.get("holder_count")),
                "report_gate_source": str(row.get("report_gate_source") or ""),
                "report_gate_hits": report_gate_hits(row),
                "enter_100_blockers": enter_100_blockers(row),
            }
        )
    return sorted(alerts, key=lambda item: safe_float(item.get("m5_change_pct")), reverse=True)


def build_late_gold_watch_alerts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for row in rows:
        reason = late_gold_watch_reason(row)
        if not reason:
            continue
        alerts.append(
            {
                "severity": "severe",
                "reason": reason,
                "symbol": str(row.get("symbol") or "?"),
                "token_address": str(row.get("token_address") or ""),
                "debot_url": str(row.get("debot_url") or ""),
                "market_cap_usd": safe_float(row.get("market_cap_usd")),
                "liquidity_usd": safe_float(row.get("liquidity_usd")),
                "m5_change_pct": safe_float(row.get("m5_change_pct")),
                "h1_change_pct": safe_float(row.get("h1_change_pct")),
                "h6_change_pct": safe_float(row.get("h6_change_pct")),
                "one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
                "m5_buys": safe_int(row.get("m5_buys") or row.get("tx_buys_m5")),
                "holder_count": safe_int(row.get("holder_count")),
                "report_gate_source": str(row.get("report_gate_source") or ""),
                "report_gate_hits": report_gate_hits(row),
                "enter_100_blockers": enter_100_blockers(row),
                "alert_market_cap_usd": safe_float(row.get("alert_market_cap_usd")),
                "alert_detector": str(row.get("alert_detector") or ""),
            }
        )
    return sorted(
        alerts,
        key=lambda item: (
            safe_float(item.get("market_cap_usd")),
            safe_float(item.get("h1_change_pct")),
            safe_float(item.get("m5_change_pct")),
        ),
        reverse=True,
    )


def _utc_from_ts(ts: int | None) -> str:
    if not ts:
        return ""
    return datetime.fromtimestamp(int(ts), UTC).isoformat(timespec="seconds")


def _row_token_address(row: dict[str, Any]) -> str:
    return str(row.get("token_address") or row.get("token") or "").strip().lower()


def _row_pair_address(row: dict[str, Any]) -> str:
    return str(row.get("pair_address") or row.get("pool_address") or row.get("pair") or "").strip().lower()


def _row_max_change_pct(row: dict[str, Any]) -> float:
    return max(
        safe_float(row.get("m5_change_pct")),
        safe_float(row.get("h1_change_pct")),
        safe_float(row.get("h6_change_pct")),
    )


def _row_dominant_change_window(row: dict[str, Any]) -> str:
    values = {
        "m5": safe_float(row.get("m5_change_pct")),
        "h1": safe_float(row.get("h1_change_pct")),
        "h6": safe_float(row.get("h6_change_pct")),
    }
    return max(values, key=values.get)


def _decode_live_recall_alert_row(row: Any) -> dict[str, Any]:
    payload = dict(row)
    try:
        payload["payload"] = json.loads(payload.pop("payload_json") or "{}")
    except json.JSONDecodeError:
        payload["payload"] = {}
        payload.pop("payload_json", None)
    return payload


def _live_recall_alerts_for_token(store: DexscreenStore, token_address: str) -> list[dict[str, Any]]:
    placeholders = ",".join("?" for _ in FORMAL_ALERT_DETECTORS)
    rows = store.db.execute(
        "SELECT * FROM alerts "
        f"WHERE detector IN ({placeholders}) "
        "AND lower(token_address)=? "
        "ORDER BY trigger_ts ASC",
        (*FORMAL_ALERT_DETECTORS, token_address.lower()),
    ).fetchall()
    return [_decode_live_recall_alert_row(row) for row in rows]


def _select_live_recall_alert_for_token(
    store: DexscreenStore,
    token_address: str,
    *,
    reference_market_cap: float,
    reference_peak_ts: int,
    first_100_ts: int,
    current_ts: int,
    max_alert_mc_ratio: float,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    alerts = _live_recall_alerts_for_token(store, token_address)
    if not alerts:
        return None, None
    first_alert = alerts[0]
    qualifying = []
    for alert in alerts:
        alert_ts = int(alert.get("trigger_ts") or 0)
        alert_market_cap = safe_float(alert.get("market_cap_usd"))
        if alert_ts <= 0 or alert_ts > int(current_ts):
            continue
        if reference_peak_ts and alert_ts > int(reference_peak_ts):
            continue
        if alert_market_cap <= 0 or reference_market_cap <= 0:
            continue
        if alert_market_cap / reference_market_cap <= max_alert_mc_ratio:
            qualifying.append(alert)
    if not qualifying:
        return None, first_alert
    return min(qualifying, key=lambda alert: (safe_float(alert.get("market_cap_usd")), int(alert.get("trigger_ts") or 0))), first_alert


def _first_100pct_snapshot_for_token(store: DexscreenStore, token_address: str) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT ts, pool_address, symbol, market_cap_usd, price_change_m5_pct, price_change_h1_pct, price_change_h6_pct "
        "FROM snapshots "
        "WHERE lower(token_address)=? "
        "AND max(coalesce(price_change_m5_pct, 0), coalesce(price_change_h1_pct, 0), coalesce(price_change_h6_pct, 0)) >= ? "
        "ORDER BY ts ASC LIMIT 1",
        (token_address.lower(), DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE),
    ).fetchone()
    return dict(row) if row else None


def _first_snapshot_for_token(store: DexscreenStore, token_address: str, current_ts: int) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT ts, pool_address, symbol, market_cap_usd FROM snapshots "
        "WHERE lower(token_address)=? AND ts<=? "
        "ORDER BY ts ASC LIMIT 1",
        (token_address.lower(), int(current_ts)),
    ).fetchone()
    return dict(row) if row else None


def _first_100k_snapshot_for_token(store: DexscreenStore, token_address: str, current_ts: int) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT ts, pool_address, symbol, market_cap_usd FROM snapshots "
        "WHERE lower(token_address)=? AND ts<=? AND market_cap_usd>=? "
        "ORDER BY ts ASC LIMIT 1",
        (token_address.lower(), int(current_ts), DEFAULT_LIVE_GAINER_RECALL_MIN_REFERENCE_MC),
    ).fetchone()
    return dict(row) if row else None


def _peak_market_cap_for_token(store: DexscreenStore, token_address: str, current_ts: int) -> dict[str, Any] | None:
    row = store.db.execute(
        "SELECT ts, pool_address, symbol, market_cap_usd FROM snapshots "
        "WHERE lower(token_address)=? AND ts<=? AND market_cap_usd IS NOT NULL "
        "ORDER BY market_cap_usd DESC, ts ASC LIMIT 1",
        (token_address.lower(), int(current_ts)),
    ).fetchone()
    return dict(row) if row else None


def _live_gainer_recall_candidate(row: dict[str, Any], *, min_change_pct: float) -> bool:
    return (
        _row_token_address(row) != ""
        and safe_int(row.get("holder_count")) > DEFAULT_GOLD_DOG_MIN_HOLDERS
        and safe_float(row.get("market_cap_usd")) > 0
        and _row_max_change_pct(row) >= min_change_pct
    )


def _live_gainer_recall_item(
    row: dict[str, Any],
    *,
    store: DexscreenStore,
    current_ts: int,
    max_alert_mc_ratio: float,
) -> dict[str, Any]:
    token_address = _row_token_address(row)
    current_market_cap = safe_float(row.get("market_cap_usd"))
    peak = _peak_market_cap_for_token(store, token_address, current_ts) or {}
    peak_market_cap = safe_float(peak.get("market_cap_usd"))
    reference_market_cap = max(current_market_cap, peak_market_cap)
    reference_peak_ts = int(peak.get("ts") or 0) if peak_market_cap >= current_market_cap and peak_market_cap > 0 else int(current_ts)
    first_snapshot = _first_snapshot_for_token(store, token_address, current_ts)
    first_100k = _first_100k_snapshot_for_token(store, token_address, current_ts)
    first_100 = _first_100pct_snapshot_for_token(store, token_address)
    first_100_ts = int((first_100 or {}).get("ts") or 0)
    hit_alert, first_alert = _select_live_recall_alert_for_token(
        store,
        token_address,
        reference_market_cap=reference_market_cap,
        reference_peak_ts=reference_peak_ts,
        first_100_ts=first_100_ts,
        current_ts=current_ts,
        max_alert_mc_ratio=max_alert_mc_ratio,
    )
    alert = hit_alert or first_alert

    alert_ts = int((alert or {}).get("trigger_ts") or 0)
    alert_market_cap = safe_float((alert or {}).get("market_cap_usd")) if alert else 0.0
    ratio = round(alert_market_cap / reference_market_cap, 6) if alert_market_cap > 0 and reference_market_cap > 0 else None

    if alert is None:
        status = "miss_no_alert"
        hit = False
    elif hit_alert is not None:
        first_100_deadline = int(first_100_ts) + DEFAULT_LIVE_GAINER_RECALL_FIRST100_GRACE_SEC if first_100_ts else 0
        status = (
            "hit_prior_low_mc_alert_before_first_100pct"
            if first_100_deadline and alert_ts <= first_100_deadline
            else "hit_low_mc_alert_before_reference_peak"
        )
        hit = True
    elif ratio is not None and ratio <= max_alert_mc_ratio and reference_peak_ts and alert_ts > reference_peak_ts:
        status = "miss_low_mc_alert_after_reference_peak"
        hit = False
    elif ratio is None or ratio > max_alert_mc_ratio:
        status = "miss_alert_mc_gt_20pct_of_reference"
        hit = False
    else:
        status = "miss_no_low_mc_alert_before_reference_peak"
        hit = False

    return {
        "status": status,
        "hit": hit,
        "symbol": str(row.get("symbol") or "?"),
        "token_address": token_address,
        "pair_address": _row_pair_address(row),
        "debot_url": str(row.get("debot_url") or f"https://app.debot.ai/token/eth/{token_address}"),
        "holder_count": safe_int(row.get("holder_count")),
        "current_market_cap_usd": current_market_cap,
        "reference_market_cap_usd": reference_market_cap,
        "reference_market_cap_source": "peak_snapshot" if safe_float(peak.get("market_cap_usd")) > current_market_cap else "current_live",
        "peak_market_cap_usd": safe_float(peak.get("market_cap_usd")),
        "peak_market_cap_utc": _utc_from_ts(int(peak.get("ts") or 0)),
        "m5_change_pct": safe_float(row.get("m5_change_pct")),
        "h1_change_pct": safe_float(row.get("h1_change_pct")),
        "h6_change_pct": safe_float(row.get("h6_change_pct")),
        "max_change_pct": _row_max_change_pct(row),
        "dominant_change_window": _row_dominant_change_window(row),
        "alert_trigger_ts": alert_ts,
        "alert_trigger_utc": _utc_from_ts(alert_ts),
        "alert_detector": str((alert or {}).get("detector") or ""),
        "alert_market_cap_usd": alert_market_cap,
        "alert_to_current_mc_ratio": round(alert_market_cap / current_market_cap, 6) if alert_market_cap > 0 and current_market_cap > 0 else None,
        "alert_to_reference_mc_ratio": ratio,
        "first_100pct_ts": first_100_ts,
        "first_100pct_utc": _utc_from_ts(first_100_ts),
        "first_100pct_market_cap_usd": safe_float((first_100 or {}).get("market_cap_usd")),
        "first_snapshot_ts": int((first_snapshot or {}).get("ts") or 0),
        "first_snapshot_utc": _utc_from_ts(int((first_snapshot or {}).get("ts") or 0)),
        "first_snapshot_market_cap_usd": safe_float((first_snapshot or {}).get("market_cap_usd")),
        "first_100k_ts": int((first_100k or {}).get("ts") or 0),
        "first_100k_utc": _utc_from_ts(int((first_100k or {}).get("ts") or 0)),
        "first_100k_market_cap_usd": safe_float((first_100k or {}).get("market_cap_usd")),
        "first_100pct_alert_grace_sec": DEFAULT_LIVE_GAINER_RECALL_FIRST100_GRACE_SEC,
        "max_alert_mc_ratio": max_alert_mc_ratio,
    }


def build_live_gainer_recall(
    rows: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int | None = None,
    min_change_pct: float = DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE,
    min_reference_market_cap_usd: float = DEFAULT_LIVE_GAINER_RECALL_MIN_REFERENCE_MC,
    max_alert_mc_ratio: float = 0.2,
) -> dict[str, Any]:
    now_ts = int(current_ts or time.time())
    candidates = [
        item
        for row in rows
        if _live_gainer_recall_candidate(row, min_change_pct=min_change_pct)
        for item in [_live_gainer_recall_item(row, store=store, current_ts=now_ts, max_alert_mc_ratio=max_alert_mc_ratio)]
        if safe_float(item.get("reference_market_cap_usd")) >= min_reference_market_cap_usd
    ]
    candidates.sort(key=lambda item: (safe_float(item.get("max_change_pct")), safe_float(item.get("reference_market_cap_usd"))), reverse=True)
    hits = [item for item in candidates if item.get("hit")]
    misses = [item for item in candidates if not item.get("hit")]
    total = len(candidates)
    return {
        "metric": "live_gainer_recall",
        "definition": "current live rows with holder_count>100, max(m5,h1,h6)>=100%, and reference/peak MC>=100k; success requires a formal alert before the reference peak/current snapshot with alert_mc/reference_mc<=20%",
        "min_change_pct": float(min_change_pct),
        "min_reference_market_cap_usd": float(min_reference_market_cap_usd),
        "max_alert_mc_ratio": float(max_alert_mc_ratio),
        "total_candidates": total,
        "hit_count": len(hits),
        "miss_count": len(misses),
        "recall_pct": round((len(hits) / total) * 100.0, 2) if total else 0.0,
        "hits": hits,
        "misses": misses,
    }


def _replay_live_gainer_recall_miss_counterfactual(
    miss_row: dict[str, Any],
    *,
    history_rows: list[dict[str, Any]],
    source_db_path: Path,
    current_ts: int,
) -> dict[str, Any]:
    import tempfile

    from dexscreen.output import update_current_strategy_replay_audit as replay_audit

    token_address = replay_audit._address(miss_row.get("token_address"))
    first_row = history_rows[0] if history_rows else {}
    last_row = history_rows[-1] if history_rows else {}
    first_seen_ts = replay_audit._safe_int(first_row.get("seen_ts"))
    with tempfile.TemporaryDirectory(prefix="live-recall-counterfactual-") as tmpdir:
        store = DexscreenStore(Path(tmpdir) / "replay.db")
        replay_audit._seed_replay_store(store, source_db_path=source_db_path, token_address=token_address)
        for row in history_rows:
            seen_ts = replay_audit._safe_int(row.get("seen_ts"))
            if seen_ts <= 0:
                continue
            board_rows = replay_audit._rebuild_board_rows(row)
            enrich_board_with_alert_outcomes(board_rows, store=store, current_ts=seen_ts)
        enrich_board_with_alert_outcomes([], store=store, current_ts=int(current_ts))
        rescue_alert = replay_audit._first_enter_100_alert(store, token_address=token_address, hit_ts=int(current_ts))
        store.db.close()
    if rescue_alert is None:
        rescue_alert = replay_audit.synthetic_late_forward_audit_rescue_alert(
            source_db_path,
            token_address=token_address,
            hit_ts=int(current_ts),
        )

    return {
        "symbol": str(miss_row.get("symbol") or "?"),
        "token_address": token_address,
        "pair_address": _row_pair_address(miss_row),
        "debot_url": str(miss_row.get("debot_url") or f"https://app.debot.ai/token/eth/{token_address}"),
        "raw_status": str(miss_row.get("status") or ""),
        "raw_alert_detector": str(miss_row.get("alert_detector") or ""),
        "raw_alert_market_cap_usd": safe_float(miss_row.get("alert_market_cap_usd")),
        "current_market_cap_usd": safe_float(miss_row.get("current_market_cap_usd")),
        "reference_market_cap_usd": safe_float(miss_row.get("reference_market_cap_usd")),
        "peak_market_cap_usd": safe_float(miss_row.get("peak_market_cap_usd")),
        "first_snapshot_ts": int(miss_row.get("first_snapshot_ts") or 0),
        "first_snapshot_utc": str(miss_row.get("first_snapshot_utc") or ""),
        "first_snapshot_market_cap_usd": safe_float(miss_row.get("first_snapshot_market_cap_usd")),
        "first_100k_ts": int(miss_row.get("first_100k_ts") or 0),
        "first_100k_utc": str(miss_row.get("first_100k_utc") or ""),
        "first_100k_market_cap_usd": safe_float(miss_row.get("first_100k_market_cap_usd")),
        "first_100pct_ts": int(miss_row.get("first_100pct_ts") or 0),
        "first_100pct_utc": str(miss_row.get("first_100pct_utc") or ""),
        "first_100pct_market_cap_usd": safe_float(miss_row.get("first_100pct_market_cap_usd")),
        "bucket": replay_audit.classify_history_bucket(history_rows),
        "row_count": len(history_rows),
        "first_seen_ts": first_seen_ts,
        "first_seen_utc": str(first_row.get("seen_utc") or replay_audit._utc_from_ts(first_seen_ts)),
        "first_seen_delay_sec": max(0, first_seen_ts - int(miss_row.get("first_snapshot_ts") or 0)) if first_seen_ts else 0,
        "first_reason": replay_audit._reason_from_candidate(first_row),
        "last_reason": replay_audit._reason_from_candidate(last_row),
        "first_seen_market_cap_usd": replay_audit._safe_float(first_row.get("market_cap_usd")),
        "first_seen_holder_count": replay_audit._safe_int(first_row.get("holder_count")) if first_row.get("holder_count") not in (None, "") else None,
        "first_seen_source_tags": replay_audit._source_tags_from_candidate(first_row),
        "first_seen_board_rank": replay_audit._first_board_rank(first_row),
        "rescued": rescue_alert is not None,
        "rescue_alert_detector": str((rescue_alert or {}).get("detector") or ""),
        "rescue_alert_origin": str((rescue_alert or {}).get("origin") or ("replayed_alert" if rescue_alert else "")),
        "rescue_alert_trigger_ts": replay_audit._safe_int((rescue_alert or {}).get("trigger_ts")),
        "rescue_alert_utc": replay_audit._utc_from_ts(replay_audit._safe_int((rescue_alert or {}).get("trigger_ts"))),
        "rescue_alert_market_cap_usd": replay_audit._safe_float((rescue_alert or {}).get("market_cap_usd")),
        "rescue_payload": (rescue_alert or {}).get("payload") or {},
    }


def _classify_live_gainer_recall_still_open_entry(
    entry: dict[str, Any],
    *,
    source_db_path: Path,
    current_ts: int,
) -> dict[str, Any]:
    from dexscreen.output import update_current_strategy_replay_audit as replay_audit

    enriched = dict(entry)
    actionable = True
    root_cause = "still_open_current_strategy"
    if str(enriched.get("bucket") or "") == "late_without_preholder":
        late_context = replay_audit.describe_unresolved_late_snapshot_context(
            source_db_path=source_db_path,
            token_address=str(enriched.get("token_address") or ""),
            first_seen_ts=int(enriched.get("first_seen_ts") or 0),
            hit_ts=int(current_ts),
        )
        enriched.update(late_context)
        no_sub100k_window = (
            int(late_context.get("pre_first_seen_sub100k_snapshot_count") or 0) == 0
            and int(late_context.get("post_first_seen_sub100k_snapshot_count") or 0) == 0
        )
        continuation_max_market_cap = safe_float(
            enter_100_continuation_gate_settings().get("continuation_market_cap_usd_max")
        )
        first_snapshot_market_cap = max(
            safe_float(enriched.get("first_snapshot_market_cap_usd")),
            safe_float(enriched.get("first_seen_market_cap_usd")),
        )
        if no_sub100k_window and continuation_max_market_cap > 0 and first_snapshot_market_cap > continuation_max_market_cap:
            root_cause = "unactionable_source_late_above_continuation_range"
            actionable = False
        elif no_sub100k_window:
            root_cause = "source_late_no_sub100k_snapshot_window"
        elif continuation_max_market_cap > 0 and first_snapshot_market_cap > continuation_max_market_cap:
            root_cause = "still_open_above_continuation_range"
            actionable = False
        else:
            root_cause = "late_without_preholder_not_rescued"
    elif str(enriched.get("bucket") or "") == "pre_holder_only":
        root_cause = "pre_holder_only_not_rescued"
    elif str(enriched.get("bucket") or "") == "pre_holder_then_late":
        root_cause = "pre_holder_then_late_not_rescued"
    elif str(enriched.get("bucket") or "") == "other_watch_reject":
        root_cause = "other_watch_reject"
    enriched["actionable"] = actionable
    enriched["root_cause"] = root_cause
    return enriched


def build_live_gainer_recall_counterfactual(
    live_gainer_recall: dict[str, Any],
    *,
    gold_hunter_output_dir: str | Path,
    source_db_path: str | Path,
    current_ts: int,
) -> dict[str, Any]:
    raw_misses = list((live_gainer_recall or {}).get("misses") or [])
    base = {
        "metric": "live_gainer_recall_counterfactual",
        "definition": "replays each raw live_gainer_recall miss through gold_hunter candidates_seen history using the current live strategy, separating misses already rescued by the current strategy from still-open misses",
        "raw_miss_count": len(raw_misses),
        "counterfactual_fixed_count": 0,
        "still_open_count": 0,
        "still_open_actionable_count": 0,
        "still_open_unactionable_count": 0,
        "coverage_by_bucket": {},
        "still_open_by_root_cause": {},
        "counterfactual_fixed": [],
        "still_open": [],
    }
    if not raw_misses:
        return {"ok": True, **base}

    gold_hunter_dir = Path(gold_hunter_output_dir)
    candidates_path = gold_hunter_dir / "candidates_seen.jsonl"
    source_db = Path(source_db_path)
    if not candidates_path.is_file():
        return {
            "ok": False,
            "error": f"missing_candidates_history:{candidates_path}",
            **base,
        }
    if not source_db.is_file():
        return {
            "ok": False,
            "error": f"missing_source_db:{source_db}",
            **base,
        }

    from dexscreen.output import update_current_strategy_replay_audit as replay_audit

    strict_records = [
        {
            "token_address": str(row.get("token_address") or ""),
            "hit_ts": int(current_ts),
        }
        for row in raw_misses
        if str(row.get("token_address") or "").strip()
    ]
    try:
        histories = replay_audit.load_candidate_histories(candidates_path=candidates_path, strict_records=strict_records)
        entries = [
            _replay_live_gainer_recall_miss_counterfactual(
                miss_row=row,
                history_rows=histories.get(replay_audit._address(row.get("token_address")), []),
                source_db_path=source_db,
                current_ts=int(current_ts),
            )
            for row in raw_misses
        ]
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            **base,
        }

    counterfactual_fixed = [row for row in entries if row.get("rescued")]
    still_open = [
        _classify_live_gainer_recall_still_open_entry(row, source_db_path=source_db, current_ts=int(current_ts))
        for row in entries
        if not row.get("rescued")
    ]
    actionable_open = [row for row in still_open if bool(row.get("actionable", True))]
    unactionable_open = [row for row in still_open if not bool(row.get("actionable", True))]
    coverage_by_bucket: dict[str, dict[str, int]] = {}
    for bucket in ("late_without_preholder", "pre_holder_then_late", "pre_holder_only", "other_watch_reject"):
        rows = [entry for entry in entries if entry.get("bucket") == bucket]
        coverage_by_bucket[bucket] = {
            "total": len(rows),
            "rescued": sum(1 for row in rows if row.get("rescued")),
        }
    still_open_by_root_cause: dict[str, int] = {}
    for row in still_open:
        key = str(row.get("root_cause") or "unknown")
        still_open_by_root_cause[key] = still_open_by_root_cause.get(key, 0) + 1
    return {
        "ok": True,
        **base,
        "counterfactual_fixed_count": len(counterfactual_fixed),
        "still_open_count": len(still_open),
        "still_open_actionable_count": len(actionable_open),
        "still_open_unactionable_count": len(unactionable_open),
        "coverage_by_bucket": coverage_by_bucket,
        "still_open_by_root_cause": still_open_by_root_cause,
        "counterfactual_fixed": counterfactual_fixed,
        "still_open": still_open,
    }


def merge_candidate_rows(
    *,
    promo: dict[str, Any],
    ignition: dict[str, Any],
    movers: dict[str, Any],
    board_rankings: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    promo_time = str(promo.get("scanned_at_utc") or iso_now())
    ignition_time = str(ignition.get("scanned_at_utc") or iso_now())
    movers_time = datetime.fromtimestamp(int(movers.get("generated_at") or int(time.time())), UTC).isoformat(timespec="seconds")
    board_rankings = board_rankings or {"matches": [], "scanned_at_utc": ""}
    board_time = str(board_rankings.get("scanned_at_utc") or iso_now())

    def add_gate_hit(entry: dict[str, Any], gate: str) -> None:
        gate_name = str(gate or "").strip()
        if not gate_name:
            return
        hits = report_gate_hits(entry)
        if gate_name not in hits:
            hits.append(gate_name)
        entry["report_gate_hits"] = hits

    def upsert(source: str, row: dict[str, Any], *, token_key: str, pair_key: str) -> None:
        token = str(row.get(token_key) or "").strip().lower()
        if not token:
            return
        entry = merged.setdefault(
            token,
            {
                "token_address": token,
                "source_rows": {},
                "source_tags": [],
                "report_eligible": False,
                "alert_eligible": False,
                "report_gate_source": "",
                "report_gate_hits": [],
            },
        )
        entry["source_rows"][source] = dict(row)
        if source not in entry["source_tags"]:
            entry["source_tags"].append(source)
        if source == "ignition" and bool(row.get("report_eligible")):
            entry["report_eligible"] = True
            entry["report_gate_source"] = str(row.get("report_gate_source") or "dex_ignition")
            add_gate_hit(entry, entry["report_gate_source"])
            if isinstance(row.get("report_gate"), dict):
                entry["report_gate"] = dict(row["report_gate"])
            if row_passes_precision_ignition_gate({**entry, **row}):
                entry["alert_eligible"] = True
                add_gate_hit(entry, "dex_ignition_precision")
                entry["report_gate_source"] = "dex_ignition_precision"
                entry["report_gate"] = precision_ignition_report_gate({**entry, **row})
            elif row_passes_precision_capture_ignition_gate({**entry, **row}):
                entry["alert_eligible"] = True
                add_gate_hit(entry, "dex_ignition_precision_capture")
                entry["report_gate_source"] = "dex_ignition_precision_capture"
                entry["report_gate"] = precision_capture_ignition_report_gate({**entry, **row})
        if source == "board_rank":
            gate = str(row.get("report_gate_source") or f"dex_rank_{row.get('timeframe') or 'unknown'}").strip()
            add_gate_hit(entry, gate)
            if isinstance(row.get("report_gate"), dict):
                entry["report_gate"] = dict(row["report_gate"])
        for field in ("symbol", "name", "description", "url", "debot_url", "debot_status"):
            if not entry.get(field) and row.get(field):
                entry[field] = row.get(field)
        pair_value = row.get(pair_key) or row.get("pair") or row.get("pool_address")
        if pair_value and not entry.get("pair_address"):
            entry["pair_address"] = pair_value
        entry["kols"] = max(safe_int(entry.get("kols")), safe_int(row.get("kols")))
        entry["kol_hold_count"] = max(safe_int(entry.get("kol_hold_count")), safe_int(row.get("kol_hold_count")))
        entry["smart_wallet_count"] = max(safe_int(entry.get("smart_wallet_count")), safe_int(row.get("smart_wallet_count")))
        if row.get("holder_count") not in (None, ""):
            entry["holder_count"] = max(safe_int(entry.get("holder_count")), safe_int(row.get("holder_count")))
        entry["report_priority_score"] = max(
            safe_int(entry.get("report_priority_score")),
            safe_int(row.get("report_priority_score")),
            safe_int(entry.get("kols")),
            safe_int(entry.get("smart_wallet_count")),
        )
        entry["has_kol_holders"] = bool(entry.get("has_kol_holders")) or bool(row.get("has_kol_holders"))
        price_candidate = safe_float(row.get("price_usd") or row.get("current_price_usd"))
        if price_candidate and not safe_float(entry.get("price_usd")):
            entry["price_usd"] = price_candidate
        for field in ("market_cap_usd", "liquidity_usd", "volume_m5_usd", "m5_change_pct", "h1_change_pct", "h6_change_pct", "one_minute_diff_pct"):
            current = safe_float(entry.get(field))
            candidate = safe_float(row.get(field))
            if candidate and (not current or abs(candidate) >= abs(current)):
                entry[field] = candidate
        for field in ("fdv_usd", "volume_h1_usd"):
            current = safe_float(entry.get(field))
            candidate = safe_float(row.get(field))
            if candidate and not current:
                entry[field] = candidate
        entry["m5_buys"] = max(safe_int(entry.get("m5_buys")), safe_int(row.get("m5_buys") or row.get("tx_buys_m5")))
        entry["m5_sells"] = max(safe_int(entry.get("m5_sells")), safe_int(row.get("m5_sells") or row.get("tx_sells_m5")))
        if source == "promo":
            event = row.get("latest_event") or {}
            entry["primary_source"] = "promo"
            entry["latest_event_type"] = str(event.get("event_type") or "promo")
            entry["latest_event_time"] = str(event.get("event_time") or promo_time)
            entry["latest_event_ts_ms"] = parse_time_ms(event.get("event_time") or event.get("event_ts_ms"))
            entry["boost_amount"] = safe_int(row.get("boost_amount"))
            entry["boost_total_amount"] = safe_int(row.get("boost_total_amount"))
        elif source == "ignition" and entry.get("primary_source") != "promo":
            entry.setdefault("primary_source", "ignition")
            entry["latest_event_type"] = "ignition"
            entry["latest_event_time"] = ignition_time
            entry["latest_event_ts_ms"] = parse_time_ms(ignition_time)
        elif source == "movers" and not entry.get("primary_source"):
            entry["primary_source"] = "movers"
            entry["latest_event_type"] = "mover"
            entry["latest_event_time"] = movers_time
            entry["latest_event_ts_ms"] = parse_time_ms(movers_time)
        elif source == "board_rank" and not entry.get("primary_source"):
            entry["primary_source"] = "board_rank"
            entry["latest_event_type"] = str(row.get("report_gate_source") or "dex_rank")
            entry["latest_event_time"] = board_time
            entry["latest_event_ts_ms"] = parse_time_ms(board_time)
        if source == "movers" and row_passes_fast_mover_gate(entry):
            add_gate_hit(entry, "dex_mover_1m")
            entry["alert_eligible"] = True
            if not bool(entry.get("report_eligible")):
                entry["report_eligible"] = True
                entry["report_gate_source"] = "dex_mover_1m"
                entry["report_gate"] = fast_mover_report_gate(entry)
                entry["primary_source"] = "movers"
                entry["latest_event_type"] = "mover"
                entry["latest_event_time"] = movers_time
                entry["latest_event_ts_ms"] = parse_time_ms(movers_time)

    for row in promo.get("matches") or []:
        upsert("promo", row, token_key="token_address", pair_key="pair")
    for row in ignition.get("matches") or []:
        upsert("ignition", row, token_key="token", pair_key="pair")
    for row in board_rankings.get("matches") or []:
        upsert("board_rank", row, token_key="token", pair_key="pair")
    for row in movers.get("movers") or []:
        mover = dict(row)
        mover["one_minute_diff_pct"] = safe_float(mover.get("one_minute_diff_pct"))
        mover["pair"] = mover.get("pool_address")
        upsert("movers", mover, token_key="token_address", pair_key="pool_address")

    board: list[dict[str, Any]] = []
    for row in merged.values():
        if row_passes_enter_100_gate(row):
            if "ENTER_100" not in report_gate_hits(row):
                row["report_gate_hits"] = report_gate_hits(row) + ["ENTER_100"]
            row["report_eligible"] = True
            row["alert_eligible"] = True
            row["alert_action"] = "ENTER_100"
            row["report_gate_source"] = "ENTER_100"
            row["report_gate"] = enter_100_report_gate(row)
            row.pop("forward_audit_action", None)
            row.pop("forward_audit_reason", None)
        elif row_is_late_gold_watch_candidate(row):
            if "LATE_GOLD_WATCH" not in report_gate_hits(row):
                row["report_gate_hits"] = report_gate_hits(row) + ["LATE_GOLD_WATCH"]
            row["report_eligible"] = True
            row["alert_eligible"] = True
            row["alert_action"] = "LATE_GOLD_WATCH"
            row["report_gate_source"] = "LATE_GOLD_WATCH"
            row["report_gate"] = late_gold_watch_report_gate(row)
            row["late_gold_reason"] = late_gold_watch_reason(row)
            row["forward_audit_action"] = "LATE_GOLD_WATCH"
            row["forward_audit_reason"] = row["late_gold_reason"]
        elif row_is_pre_holder_gold_watch_candidate(row):
            if "PRE_HOLDER_GOLD_WATCH" not in report_gate_hits(row):
                row["report_gate_hits"] = report_gate_hits(row) + ["PRE_HOLDER_GOLD_WATCH"]
            row["report_eligible"] = True
            row["alert_eligible"] = True
            row["alert_action"] = "PRE_HOLDER_GOLD_WATCH"
            row["report_gate_source"] = "PRE_HOLDER_GOLD_WATCH"
            row["report_gate"] = pre_holder_gold_watch_report_gate(row)
            row["forward_audit_action"] = "PRE_HOLDER_GOLD_WATCH"
            row["forward_audit_reason"] = pre_holder_gold_watch_reason(row)
        elif row_is_unknown_holder_gold_watch_candidate(row):
            if "UNKNOWN_HOLDER_GOLD_WATCH" not in report_gate_hits(row):
                row["report_gate_hits"] = report_gate_hits(row) + ["UNKNOWN_HOLDER_GOLD_WATCH"]
            row["report_eligible"] = True
            row["alert_eligible"] = True
            row["alert_action"] = "UNKNOWN_HOLDER_GOLD_WATCH"
            row["report_gate_source"] = "UNKNOWN_HOLDER_GOLD_WATCH"
            row["report_gate"] = unknown_holder_gold_watch_report_gate(row)
            row["forward_audit_action"] = "UNKNOWN_HOLDER_GOLD_WATCH"
            row["forward_audit_reason"] = unknown_holder_gold_watch_reason(row)
        elif row_is_source_blind_watch_candidate(row):
            row["forward_audit_action"] = SOURCE_BLIND_DETECTOR
            row["forward_audit_reason"] = source_blind_watch_reason(row)
        elif row_is_strong_m5_shadow_candidate(row):
            row["forward_audit_action"] = "SHADOW_M5_120"
            row["forward_audit_reason"] = "strong_m5_not_enter_100"
        row.setdefault("symbol", "?")
        row.setdefault("name", row.get("symbol") or "?")
        row.setdefault("description", "")
        row.setdefault("url", row.get("debot_url") or "")
        row.setdefault("debot_url", row.get("url") or "")
        row["source_tags"] = sorted(row.get("source_tags") or [])
        board.append(row)
    return sorted(board, key=candidate_sort_key)


def _trigger_ts_from_board_row(row: dict[str, Any], *, fallback_ts: int) -> int:
    raw_ms = row.get("latest_event_ts_ms")
    try:
        if raw_ms not in (None, ""):
            return max(1, int(raw_ms) // 1000)
    except (TypeError, ValueError):
        pass
    trigger_ms = parse_time_ms(row.get("latest_event_time"))
    if trigger_ms > 0:
        return max(1, trigger_ms // 1000)
    return max(1, int(fallback_ts))


def _build_snapshot_pre_holder_follow_up_rows(
    *,
    rows: list[dict[str, Any]],
    store: DexscreenStore,
    current_ts: int,
) -> list[dict[str, Any]]:
    existing_tokens = {
        str(row.get("token_address") or "").strip().lower()
        for row in rows
        if str(row.get("token_address") or "").strip()
    }
    existing_pairs = {
        str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip().lower()
        for row in rows
        if str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip()
    }
    min_trigger_ts = max(0, int(current_ts) - int(DEFAULT_ALERT_OUTCOME_6H_WINDOW_SEC))
    seed_rows = store.db.execute(
        "SELECT * FROM forward_audits "
        "WHERE action=? AND trigger_ts BETWEEN ? AND ? "
        "ORDER BY trigger_ts ASC",
        (PRE_HOLDER_DETECTOR, int(min_trigger_ts), int(current_ts)),
    ).fetchall()
    earliest_by_pair_token: dict[tuple[str, str], sqlite3.Row] = {}
    for row in seed_rows:
        pair = str(row["pool_address"] or "").strip().lower()
        token = str(row["token_address"] or "").strip().lower()
        if not pair or not token:
            continue
        earliest_by_pair_token.setdefault((pair, token), row)

    synthetic_rows: list[dict[str, Any]] = []
    for (pair_address, token_address), seed_row in earliest_by_pair_token.items():
        if token_address in existing_tokens or pair_address in existing_pairs:
            continue
        if store.get_latest_alert_for_token(token_address=token_address, detector="ENTER_100") is not None:
            continue
        pre_holder_seed = dict(seed_row)
        try:
            pre_holder_seed["payload"] = json.loads(pre_holder_seed.pop("payload_json") or "{}")
        except json.JSONDecodeError:
            pre_holder_seed["payload"] = {}
            pre_holder_seed.pop("payload_json", None)
        snapshot_rows = store.db.execute(
            "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ts ASC",
            (pair_address, int(seed_row["trigger_ts"]), int(current_ts)),
        ).fetchall()
        for snapshot in snapshot_rows:
            candidate = {
                "token_address": token_address,
                "pair_address": pair_address,
                "pair": pair_address,
                "market_cap_usd": snapshot["market_cap_usd"],
                "liquidity_usd": snapshot["liquidity_usd"],
                "holder_count": snapshot["holder_count"],
                "m5_buys": snapshot["tx_buys_m5"],
                "tx_buys_m5": snapshot["tx_buys_m5"],
                "m5_change_pct": snapshot["price_change_m5_pct"],
                "h1_change_pct": snapshot["price_change_h1_pct"],
                "h6_change_pct": snapshot["price_change_h6_pct"],
            }
            gate = pre_holder_follow_up_gate(candidate, pre_holder_seed)
            if not gate:
                continue
            synthetic_rows.append(
                {
                    "token_address": token_address,
                    "pair_address": pair_address,
                    "pair": pair_address,
                    "pool_address": pair_address,
                    "symbol": str(snapshot["symbol"] or pre_holder_seed["payload"].get("symbol") or "?"),
                    "name": str(
                        snapshot["token_name"]
                        or pre_holder_seed["payload"].get("symbol")
                        or snapshot["symbol"]
                        or "?"
                    ),
                    "token_name": str(
                        snapshot["token_name"]
                        or pre_holder_seed["payload"].get("symbol")
                        or snapshot["symbol"]
                        or "?"
                    ),
                    "price_usd": safe_float(snapshot["price_usd"]) or 1e-12,
                    "market_cap_usd": safe_float(snapshot["market_cap_usd"]),
                    "fdv_usd": safe_float(snapshot["fdv_usd"]) or safe_float(snapshot["market_cap_usd"]),
                    "liquidity_usd": safe_float(snapshot["liquidity_usd"]),
                    "volume_m5_usd": safe_float(snapshot["volume_m5_usd"]),
                    "volume_h1_usd": safe_float(snapshot["volume_h1_usd"]),
                    "m5_change_pct": safe_float(snapshot["price_change_m5_pct"]),
                    "h1_change_pct": safe_float(snapshot["price_change_h1_pct"]),
                    "h6_change_pct": safe_float(snapshot["price_change_h6_pct"]),
                    "m5_buys": safe_int(snapshot["tx_buys_m5"]),
                    "m5_sells": safe_int(snapshot["tx_sells_m5"]),
                    "holder_count": safe_int(snapshot["holder_count"]) if snapshot["holder_count"] is not None else None,
                    "source_tags": ["snapshot_follow_up"],
                    "report_gate_hits": [FOLLOW_UP_GATE, "ENTER_100"],
                    "report_gate_source": "ENTER_100",
                    "report_gate": gate,
                    "report_eligible": True,
                    "alert_eligible": True,
                    "alert_action": "ENTER_100",
                    "pre_holder_follow_up_reason": str(gate.get("gate_logic") or "pre_holder_confirmed_after_holder_cross"),
                    "pre_holder_trigger_ts": gate["pre_holder_trigger_ts"],
                    "pre_holder_market_cap_usd": gate["pre_holder_market_cap_usd"],
                    "latest_event_ts_ms": int(snapshot["ts"] or 0) * 1000,
                    "latest_event_type": "snapshot_follow_up",
                }
            )
            break
    return synthetic_rows


def _build_snapshot_source_blind_follow_up_rows(
    *,
    rows: list[dict[str, Any]],
    store: DexscreenStore,
    current_ts: int,
) -> list[dict[str, Any]]:
    existing_tokens = {
        str(row.get("token_address") or "").strip().lower()
        for row in rows
        if str(row.get("token_address") or "").strip()
    }
    existing_pairs = {
        str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip().lower()
        for row in rows
        if str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip()
    }
    min_trigger_ts = max(0, int(current_ts) - int(DEFAULT_ALERT_OUTCOME_6H_WINDOW_SEC))
    seed_rows = store.db.execute(
        "SELECT * FROM forward_audits "
        "WHERE action=? AND trigger_ts BETWEEN ? AND ? "
        "ORDER BY trigger_ts ASC",
        (SOURCE_BLIND_DETECTOR, int(min_trigger_ts), int(current_ts)),
    ).fetchall()
    earliest_by_pair_token: dict[tuple[str, str], sqlite3.Row] = {}
    for row in seed_rows:
        pair = str(row["pool_address"] or "").strip().lower()
        token = str(row["token_address"] or "").strip().lower()
        if not pair or not token:
            continue
        earliest_by_pair_token.setdefault((pair, token), row)

    synthetic_rows: list[dict[str, Any]] = []
    for (pair_address, token_address), seed_row in earliest_by_pair_token.items():
        if token_address in existing_tokens or pair_address in existing_pairs:
            continue
        if store.get_latest_alert_for_token(token_address=token_address, detector="ENTER_100") is not None:
            continue
        seed = dict(seed_row)
        try:
            seed["payload"] = json.loads(seed.pop("payload_json") or "{}")
        except json.JSONDecodeError:
            seed["payload"] = {}
            seed.pop("payload_json", None)
        snapshot_rows = store.db.execute(
            "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ts ASC",
            (pair_address, int(seed_row["trigger_ts"]), int(current_ts)),
        ).fetchall()
        for snapshot in snapshot_rows:
            candidate = {
                "token_address": token_address,
                "pair_address": pair_address,
                "pair": pair_address,
                "market_cap_usd": snapshot["market_cap_usd"],
                "liquidity_usd": snapshot["liquidity_usd"],
                "holder_count": snapshot["holder_count"],
                "m5_buys": snapshot["tx_buys_m5"],
                "tx_buys_m5": snapshot["tx_buys_m5"],
                "m5_change_pct": snapshot["price_change_m5_pct"],
                "h1_change_pct": snapshot["price_change_h1_pct"],
                "h6_change_pct": snapshot["price_change_h6_pct"],
            }
            gate = source_blind_follow_up_gate(candidate, seed)
            if not gate:
                continue
            synthetic_rows.append(
                {
                    "token_address": token_address,
                    "pair_address": pair_address,
                    "pair": pair_address,
                    "pool_address": pair_address,
                    "symbol": str(snapshot["symbol"] or seed["payload"].get("symbol") or "?"),
                    "name": str(snapshot["token_name"] or snapshot["symbol"] or seed["payload"].get("symbol") or "?"),
                    "token_name": str(snapshot["token_name"] or snapshot["symbol"] or seed["payload"].get("symbol") or "?"),
                    "price_usd": safe_float(snapshot["price_usd"]) or 1e-12,
                    "market_cap_usd": safe_float(snapshot["market_cap_usd"]),
                    "fdv_usd": safe_float(snapshot["fdv_usd"]) or safe_float(snapshot["market_cap_usd"]),
                    "liquidity_usd": safe_float(snapshot["liquidity_usd"]),
                    "volume_m5_usd": safe_float(snapshot["volume_m5_usd"]),
                    "volume_h1_usd": safe_float(snapshot["volume_h1_usd"]),
                    "m5_change_pct": safe_float(snapshot["price_change_m5_pct"]),
                    "h1_change_pct": safe_float(snapshot["price_change_h1_pct"]),
                    "h6_change_pct": safe_float(snapshot["price_change_h6_pct"]),
                    "m5_buys": safe_int(snapshot["tx_buys_m5"]),
                    "m5_sells": safe_int(snapshot["tx_sells_m5"]),
                    "holder_count": safe_int(snapshot["holder_count"]) if snapshot["holder_count"] is not None else None,
                    "source_tags": ["snapshot_source_blind_follow_up"],
                    "report_gate_hits": [SOURCE_BLIND_FOLLOW_UP_GATE, "ENTER_100"],
                    "report_gate_source": "ENTER_100",
                    "report_gate": gate,
                    "report_eligible": True,
                    "alert_eligible": True,
                    "alert_action": "ENTER_100",
                    "source_blind_follow_up_reason": gate["gate_logic"],
                    "source_blind_trigger_ts": gate["source_blind_trigger_ts"],
                    "source_blind_market_cap_usd": gate["source_blind_market_cap_usd"],
                    "latest_event_ts_ms": int(snapshot["ts"] or 0) * 1000,
                    "latest_event_type": "snapshot_source_blind_follow_up",
                }
            )
            break
    return synthetic_rows


def _get_recent_late_pre100_live_context_snapshot(
    *,
    store: DexscreenStore,
    pair_address: str,
    token_address: str,
    current_ts: int,
) -> dict[str, Any] | None:
    min_ts = max(0, int(current_ts) - int(LATE_PRE100_LIVE_CONTEXT_LOOKBACK_SEC))
    rows = store.db.execute(
        "SELECT ts, token_address, pool_address, market_cap_usd, liquidity_usd, price_change_m5_pct, price_change_h1_pct, "
        "price_change_h6_pct, tx_buys_m5, holder_count, raw_json "
        "FROM snapshots WHERE pool_address=? AND lower(token_address)=? AND ts BETWEEN ? AND ? "
        "AND market_cap_usd < 100000 ORDER BY market_cap_usd DESC, ts DESC",
        (pair_address, token_address.lower(), int(min_ts), int(current_ts)),
    ).fetchall()
    for row in rows:
        try:
            raw = json.loads(row["raw_json"] or "{}")
        except json.JSONDecodeError:
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        if str(raw.get("source") or "").strip() != "live_board":
            continue
        snapshot = {
            "ts": int(row["ts"] or 0),
            "token_address": token_address.lower(),
            "pair_address": pair_address,
            "pair": pair_address,
            "pool_address": pair_address,
            "market_cap_usd": safe_float(row["market_cap_usd"]),
            "liquidity_usd": safe_float(row["liquidity_usd"]),
            "m5_change_pct": safe_float(row["price_change_m5_pct"]),
            "h1_change_pct": safe_float(row["price_change_h1_pct"]),
            "h6_change_pct": safe_float(row["price_change_h6_pct"]),
            "m5_buys": safe_int(row["tx_buys_m5"]),
            "tx_buys_m5": safe_int(row["tx_buys_m5"]),
            "holder_count": safe_int(row["holder_count"]) if row["holder_count"] not in (None, "") else None,
        }
        if max(
            safe_float(snapshot.get("m5_change_pct")),
            safe_float(snapshot.get("h1_change_pct")),
            safe_float(snapshot.get("h6_change_pct")),
        ) >= DEFAULT_LATE_GOLD_WATCH_MIN_CHANGE:
            continue
        return snapshot
    return None


def _hydrate_late_follow_up_candidate(*, audit_row: sqlite3.Row, snapshot: sqlite3.Row | None) -> dict[str, Any]:
    try:
        payload = json.loads(audit_row["payload_json"] or "{}")
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    pair_address = str(audit_row["pool_address"] or "").strip().lower()
    token_address = str(audit_row["token_address"] or "").strip().lower()
    candidate = dict(payload)
    candidate["market_cap_usd"] = safe_float(audit_row["market_cap_usd"])
    candidate["token_address"] = token_address
    candidate["pair_address"] = pair_address
    candidate["pair"] = pair_address
    candidate["pool_address"] = pair_address
    if snapshot is not None:
        if safe_float(candidate.get("liquidity_usd")) <= 0 and snapshot["liquidity_usd"] not in (None, ""):
            candidate["liquidity_usd"] = safe_float(snapshot["liquidity_usd"])
        if candidate.get("m5_buys") in (None, "") and snapshot["tx_buys_m5"] not in (None, ""):
            candidate["m5_buys"] = safe_int(snapshot["tx_buys_m5"])
        if candidate.get("holder_count") in (None, "") and snapshot["holder_count"] not in (None, ""):
            candidate["holder_count"] = safe_int(snapshot["holder_count"])
        for candidate_key, snapshot_key in (
            ("m5_change_pct", "price_change_m5_pct"),
            ("h1_change_pct", "price_change_h1_pct"),
            ("h6_change_pct", "price_change_h6_pct"),
            ("price_usd", "price_usd"),
            ("fdv_usd", "fdv_usd"),
        ):
            if candidate.get(candidate_key) in (None, "") and snapshot[snapshot_key] not in (None, ""):
                candidate[candidate_key] = safe_float(snapshot[snapshot_key])
    return candidate


def _build_snapshot_late_follow_up_rows(
    *,
    rows: list[dict[str, Any]],
    store: DexscreenStore,
    current_ts: int,
) -> list[dict[str, Any]]:
    existing_tokens = {
        str(row.get("token_address") or "").strip().lower()
        for row in rows
        if str(row.get("token_address") or "").strip()
    }
    existing_pairs = {
        str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip().lower()
        for row in rows
        if str(row.get("pair_address") or row.get("pair") or row.get("pool_address") or "").strip()
    }
    min_trigger_ts = max(0, int(current_ts) - int(DEFAULT_ALERT_OUTCOME_6H_WINDOW_SEC))
    seed_rows = store.db.execute(
        "SELECT * FROM forward_audits "
        "WHERE action='LATE_GOLD_WATCH' AND trigger_ts BETWEEN ? AND ? "
        "ORDER BY trigger_ts ASC",
        (int(min_trigger_ts), int(current_ts)),
    ).fetchall()
    by_pair_token: dict[tuple[str, str], list[sqlite3.Row]] = {}
    for row in seed_rows:
        pair = str(row["pool_address"] or "").strip().lower()
        token = str(row["token_address"] or "").strip().lower()
        if not pair or not token:
            continue
        by_pair_token.setdefault((pair, token), []).append(row)

    synthetic_rows: list[dict[str, Any]] = []
    for (pair_address, token_address), audit_rows in by_pair_token.items():
        if token_address in existing_tokens or pair_address in existing_pairs:
            continue
        if store.get_latest_alert_for_token(token_address=token_address, detector="ENTER_100") is not None:
            continue
        rescued = None
        for audit_row in audit_rows:
            snapshot_rows = store.db.execute(
                "SELECT * FROM snapshots WHERE pool_address=? AND ts BETWEEN ? AND ? ORDER BY ts ASC",
                (pair_address, max(0, int(audit_row["trigger_ts"]) - 120), int(current_ts)),
            ).fetchall()
            for snapshot in snapshot_rows:
                candidate = _hydrate_late_follow_up_candidate(audit_row=audit_row, snapshot=snapshot)
                if not row_passes_enter_100_gate(candidate):
                    continue
                rescued = (audit_row, snapshot, candidate)
                break
            if rescued is not None:
                break
        if rescued is None:
            continue
        audit_row, snapshot, candidate = rescued
        synthetic_rows.append(
            {
                "token_address": token_address,
                "pair_address": pair_address,
                "pair": pair_address,
                "pool_address": pair_address,
                "symbol": str(snapshot["symbol"] or candidate.get("symbol") or "?"),
                "name": str(snapshot["token_name"] or snapshot["symbol"] or candidate.get("name") or candidate.get("symbol") or "?"),
                "token_name": str(snapshot["token_name"] or snapshot["symbol"] or candidate.get("name") or candidate.get("symbol") or "?"),
                "price_usd": safe_float(snapshot["price_usd"]) or safe_float(candidate.get("price_usd")) or 1e-12,
                "market_cap_usd": safe_float(audit_row["market_cap_usd"]),
                "fdv_usd": safe_float(snapshot["fdv_usd"]) or safe_float(candidate.get("fdv_usd")) or safe_float(audit_row["market_cap_usd"]),
                "liquidity_usd": safe_float(candidate.get("liquidity_usd")),
                "volume_m5_usd": safe_float(snapshot["volume_m5_usd"]),
                "volume_h1_usd": safe_float(snapshot["volume_h1_usd"]),
                "m5_change_pct": safe_float(candidate.get("m5_change_pct")),
                "h1_change_pct": safe_float(candidate.get("h1_change_pct")),
                "h6_change_pct": safe_float(candidate.get("h6_change_pct")),
                "m5_buys": safe_int(candidate.get("m5_buys") or candidate.get("tx_buys_m5")),
                "m5_sells": safe_int(snapshot["tx_sells_m5"]),
                "holder_count": safe_int(candidate.get("holder_count")) if candidate.get("holder_count") not in (None, "") else None,
                "source_tags": ["snapshot_late_follow_up"],
                "report_gate_hits": ["LATE_SNAPSHOT_FOLLOW_UP", "ENTER_100"],
                "report_gate_source": "ENTER_100",
                "report_gate": {"gate_logic": "late_forward_audit_snapshot_reentry"},
                "report_eligible": True,
                "alert_eligible": True,
                "alert_action": "ENTER_100",
                "late_follow_up_reason": "late_forward_audit_snapshot_reentry",
                "late_trigger_ts": safe_int(audit_row["trigger_ts"]),
                "late_seed_market_cap_usd": safe_float(audit_row["market_cap_usd"]),
                "latest_event_ts_ms": int(snapshot["ts"] or 0) * 1000,
                "latest_event_type": "snapshot_late_follow_up",
            }
        )
    return synthetic_rows


def _get_recent_snapshot_gold_achiever(
    *,
    store: DexscreenStore,
    pair_address: str,
    token_address: str,
    current_ts: int,
) -> dict[str, Any] | None:
    if not pair_address and not token_address:
        return None
    min_reference_ts = max(0, int(current_ts) - int(SNAPSHOT_GOLD_FOLLOW_UP_LOOKBACK_SEC))
    try:
        rows = store.db.execute(
            "SELECT * FROM achievers_seen "
            "WHERE source='snapshot_scan' AND coverage_status='FN' "
            "AND reference_ts BETWEEN ? AND ? "
            "AND (pair_address=? OR token_address=?) "
            "ORDER BY reference_ts DESC",
            (int(min_reference_ts), int(current_ts), str(pair_address or "").lower(), str(token_address or "").lower()),
        ).fetchall()
    except sqlite3.OperationalError:
        return None
    if not rows:
        return None
    for row in rows:
        payload = dict(row)
        status = str(payload.get("current_strategy_status") or "").strip().lower()
        if status == "rescued":
            continue
        if payload.get("actionable") is not None and int(payload.get("actionable") or 0) == 0 and status:
            continue
        return payload
    return None


def enrich_board_with_alert_outcomes(
    rows: list[dict[str, Any]],
    *,
    store: DexscreenStore,
    current_ts: int,
    adjudication_states: dict[str, Any] | None = None,
    adjudication_scheduler: Any | None = None,
) -> list[dict[str, Any]]:
    rows = (
        list(rows)
        + _build_snapshot_pre_holder_follow_up_rows(rows=list(rows), store=store, current_ts=current_ts)
        + _build_snapshot_source_blind_follow_up_rows(rows=list(rows), store=store, current_ts=current_ts)
        + _build_snapshot_late_follow_up_rows(rows=list(rows), store=store, current_ts=current_ts)
    )
    enriched: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        pair_address = str(item.get("pair_address") or item.get("pair") or item.get("pool_address") or "").strip().lower()
        token_address = str(item.get("token_address") or "").strip().lower()
        latest_token_enter_100 = (
            store.get_latest_alert_for_token(token_address=token_address, detector="ENTER_100")
            if token_address
            else None
        )
        if latest_token_enter_100 is not None:
            item["token_has_enter_100_alert"] = True
            item["token_enter_100_trigger_ts"] = int(latest_token_enter_100.get("trigger_ts") or 0)
            item["token_enter_100_market_cap_usd"] = safe_float(latest_token_enter_100.get("market_cap_usd"))
            if str(item.get("alert_action") or "").strip() == "LATE_GOLD_WATCH":
                item["alert_action"] = ""
                item["alert_eligible"] = False
                item["report_eligible"] = False
                item["late_gold_reason"] = "already_enter_100_alerted"
                item.pop("forward_audit_action", None)
                item.pop("forward_audit_reason", None)
        if pair_address and not row_is_formal_alert_eligible(item):
            pre_holder_seed = store.get_earliest_forward_audit(pool_address=pair_address, action=PRE_HOLDER_DETECTOR)
            if pre_holder_seed is None and token_address:
                pre_holder_seed = store.get_latest_alert_for_token(
                    token_address=token_address,
                    detector=PRE_HOLDER_DETECTOR,
                )
            apply_pre_holder_follow_up_promotion(item, pre_holder_seed)
        if pair_address and not row_is_formal_alert_eligible(item):
            source_blind_seed = store.get_earliest_forward_audit(pool_address=pair_address, action=SOURCE_BLIND_DETECTOR)
            apply_source_blind_follow_up_promotion(item, source_blind_seed)
        if pair_address and latest_token_enter_100 is None and not row_is_formal_alert_eligible(item):
            late_pre100_reference = _get_recent_late_pre100_live_context_snapshot(
                store=store,
                pair_address=pair_address,
                token_address=token_address,
                current_ts=current_ts,
            )
            apply_late_pre100_live_context_follow_up_promotion(item, late_pre100_reference)
        if pair_address and latest_token_enter_100 is None and not row_is_formal_alert_eligible(item):
            snapshot_gold_seed = _get_recent_snapshot_gold_achiever(
                store=store,
                pair_address=pair_address,
                token_address=token_address,
                current_ts=current_ts,
            )
            apply_snapshot_gold_follow_up_promotion(item, snapshot_gold_seed)
        candidate_class = classify_narrative_candidate(item)
        item["candidate_class"] = candidate_class
        if candidate_class in {BOUNDARY_FORMAL_CLASS, PROMOTABLE_NEAR_MISS_CLASS}:
            item["adjudicator_mode"] = "boundary_only"
        state: dict[str, Any] | None = None
        if isinstance(adjudication_states, dict) and token_address:
            raw_state = adjudication_states.get(token_address)
            if raw_state is not None:
                state = raw_state.as_dict() if hasattr(raw_state, "as_dict") else dict(raw_state)
        if candidate_class == BOUNDARY_FORMAL_CLASS:
            if state is None or str(state.get("status") or "") != "done":
                item["alert_eligible"] = False
                item["decision_path"] = "quant_formal->pending_narrative"
                item["adjudicator_result"] = "pending"
                if callable(adjudication_scheduler):
                    adjudication_scheduler(item)
            else:
                item["adjudicator_result"] = str(state.get("adjudicator_result") or "")
                item["adjudicator_failure_reason"] = str(state.get("adjudicator_failure_reason") or "")
                decision = str(state.get("decision") or "")
                if decision == ALLOW_FORMAL_DECISION:
                    item["decision_path"] = "quant_formal->narrative_allow"
                elif decision in {VETO_FORMAL_DECISION, REJECT_DECISION}:
                    item["alert_eligible"] = False
                    item["decision_path"] = "quant_formal->narrative_veto"
                else:
                    item["alert_eligible"] = False
                    item["decision_path"] = "quant_formal->narrative_hold"
        elif candidate_class == PROMOTABLE_NEAR_MISS_CLASS:
            if row_is_late_gold_watch_promotable_near_miss(item):
                item["decision_path"] = "near_miss->quant_late_watch_skip"
                item["adjudicator_result"] = "not_run_late_watch_skip"
                item["adjudicator_mode"] = "quant_late_watch_skip"
            elif state is not None and str(state.get("status") or "") == "done":
                item["adjudicator_result"] = str(state.get("adjudicator_result") or "")
                item["adjudicator_failure_reason"] = str(state.get("adjudicator_failure_reason") or "")
                if str(state.get("decision") or "") == PROMOTE_TO_FORMAL_DECISION:
                    item["alert_action"] = "ENTER_100"
                    item["report_gate_source"] = "ENTER_100"
                    item["alert_eligible"] = True
                    item["report_eligible"] = True
                    if "ENTER_100" not in report_gate_hits(item):
                        item["report_gate_hits"] = report_gate_hits(item) + ["ENTER_100"]
                    item["decision_path"] = "near_miss->narrative_promote"
                else:
                    item["decision_path"] = "near_miss->narrative_reject"
            else:
                item["decision_path"] = "near_miss->pending_narrative"
                item["adjudicator_result"] = "pending"
                if callable(adjudication_scheduler):
                    adjudication_scheduler(item)
        if row_is_formal_alert_eligible(item):
            item.update(
                strategy_provenance_payload(
                    item,
                    candidate_class=candidate_class,
                    decision_path=str(item.get("decision_path") or "quant_formal"),
                )
            )
        elif item.get("forward_audit_action"):
            item.update(
                strategy_provenance_payload(
                    item,
                    candidate_class=candidate_class,
                    decision_path=str(item.get("decision_path") or "quant_forward_audit"),
                )
            )
        else:
            item.update(
                strategy_provenance_payload(
                    item,
                    candidate_class=candidate_class,
                    decision_path=str(item.get("decision_path") or "quant_context_only"),
                )
            )
        if pair_address:
            _persist_live_board_snapshot(store=store, item=item, pair_address=pair_address, current_ts=current_ts)
        if pair_address and item.get("forward_audit_action") and item.get("market_cap_usd") is not None:
            trigger_ts = int(current_ts)
            store.record_forward_audit(
                action=str(item.get("forward_audit_action") or ""),
                pool_address=pair_address,
                token_address=str(item.get("token_address") or ""),
                trigger_ts=trigger_ts,
                market_cap_usd=safe_float(item.get("market_cap_usd")),
                payload={
                    **strategy_provenance_payload(
                        item,
                        candidate_class="forward_audit_watch",
                        decision_path="quant_forward_audit",
                    ),
                    "symbol": item.get("symbol"),
                    "reason": item.get("forward_audit_reason") or "",
                    "source_tags": item.get("source_tags") or [],
                    "report_gate_hits": report_gate_hits(item),
                    "one_minute_diff_pct": safe_float(item.get("one_minute_diff_pct")),
                    "m5_change_pct": safe_float(item.get("m5_change_pct")),
                    "h1_change_pct": safe_float(item.get("h1_change_pct")),
                    "h6_change_pct": safe_float(item.get("h6_change_pct")),
                    "m5_buys": safe_int(item.get("m5_buys")),
                    "holder_count": safe_int(item.get("holder_count")) if item.get("holder_count") not in (None, "") else None,
                    "enter_100_blockers": enter_100_blockers(item),
                },
            )
        if pair_address and row_is_formal_alert_eligible(item) and item.get("market_cap_usd") is not None:
            detector = str(item.get("report_gate_source") or "").strip() or "live_monitor"
            trigger_ts = int(current_ts)
            if store.should_emit_alert(
                detector=detector,
                pool_address=pair_address,
                trigger_ts=trigger_ts,
                cooldown_seconds=DEFAULT_ALERT_OUTCOME_WINDOW_SEC,
            ):
                store.record_alert(
                    detector=detector,
                    pool_address=pair_address,
                    token_address=str(item.get("token_address") or ""),
                    trigger_ts=trigger_ts,
                    market_cap_usd=safe_float(item.get("market_cap_usd")),
                    payload={
                        **strategy_provenance_payload(
                            item,
                            candidate_class="formal_alert",
                            decision_path="quant_formal",
                        ),
                        "symbol": item.get("symbol"),
                        "source_tags": item.get("source_tags") or [],
                        "report_gate_hits": report_gate_hits(item),
                        "one_minute_diff_pct": safe_float(item.get("one_minute_diff_pct")),
                        "m5_change_pct": safe_float(item.get("m5_change_pct")),
                        "m5_buys": safe_int(item.get("m5_buys")),
                        "alert_action": str(item.get("alert_action") or ""),
                        "kols": safe_int(item.get("kols")),
                        "kol_hold_count": safe_int(item.get("kol_hold_count")),
                        "smart_wallet_count": safe_int(item.get("smart_wallet_count")),
                        "holder_count": safe_int(item.get("holder_count")) if item.get("holder_count") not in (None, "") else None,
                        "pre_holder_trigger_ts": safe_int(item.get("pre_holder_trigger_ts")),
                        "pre_holder_market_cap_usd": safe_float(item.get("pre_holder_market_cap_usd")),
                        "pre_holder_follow_up_reason": str(item.get("pre_holder_follow_up_reason") or ""),
                        "source_blind_trigger_ts": safe_int(item.get("source_blind_trigger_ts")),
                        "source_blind_market_cap_usd": safe_float(item.get("source_blind_market_cap_usd")),
                        "source_blind_follow_up_reason": str(item.get("source_blind_follow_up_reason") or ""),
                        "late_trigger_ts": safe_int(item.get("late_trigger_ts")),
                        "late_seed_market_cap_usd": safe_float(item.get("late_seed_market_cap_usd")),
                        "late_follow_up_reason": str(item.get("late_follow_up_reason") or ""),
                        "late_pre100_reference_ts": safe_int(item.get("late_pre100_reference_ts")),
                        "late_pre100_reference_mc": safe_float(item.get("late_pre100_reference_mc")),
                        "late_pre100_live_context_follow_up_reason": str(item.get("late_pre100_live_context_follow_up_reason") or ""),
                        "snapshot_gold_reference_ts": safe_int(item.get("snapshot_gold_reference_ts")),
                        "snapshot_gold_reference_mc": safe_float(item.get("snapshot_gold_reference_mc")),
                        "snapshot_gold_hit_ts": safe_int(item.get("snapshot_gold_hit_ts")),
                        "snapshot_gold_peak_market_cap_usd": safe_float(item.get("snapshot_gold_peak_market_cap_usd")),
                        "snapshot_gold_follow_up_reason": str(item.get("snapshot_gold_follow_up_reason") or ""),
                    },
                )
        latest_alert = store.get_latest_alert(pool_address=pair_address) if pair_address else None
        if latest_alert is not None:
            outcome = store.refresh_alert_outcome(
                detector=str(latest_alert.get("detector") or ""),
                pool_address=pair_address,
                trigger_ts=int(latest_alert.get("trigger_ts") or 0),
                current_ts=int(current_ts),
                window_seconds=DEFAULT_ALERT_OUTCOME_WINDOW_SEC,
                success_gain_pct=DEFAULT_ALERT_OUTCOME_TARGET_GAIN_PCT,
            )
            if outcome is not None:
                item["alert_detector"] = latest_alert.get("detector")
                item["alert_trigger_ts"] = int(latest_alert.get("trigger_ts") or 0)
                item["alert_market_cap_usd"] = safe_float(latest_alert.get("market_cap_usd"))
                item["alert_peak_market_cap_usd_1h"] = safe_float(outcome.get("peak_market_cap_usd"))
                item["alert_peak_market_cap_ts_1h"] = int(outcome.get("peak_market_cap_ts") or 0)
                item["alert_gain_pct_1h"] = safe_float(outcome.get("gain_pct"))
                item["alert_outcome_status_1h"] = str(outcome.get("status") or "")
                item["alert_outcome_success_1h"] = bool(outcome.get("success"))
                item["alert_window_end_ts_1h"] = int(outcome.get("window_end_ts") or 0)
            outcome_6h = store.refresh_alert_outcome_6h(
                detector=str(latest_alert.get("detector") or ""),
                pool_address=pair_address,
                trigger_ts=int(latest_alert.get("trigger_ts") or 0),
                current_ts=int(current_ts),
                window_seconds=DEFAULT_ALERT_OUTCOME_6H_WINDOW_SEC,
                success_gain_pct=DEFAULT_ALERT_OUTCOME_TARGET_GAIN_PCT,
            )
            if outcome_6h is not None:
                item["alert_peak_market_cap_usd_6h"] = safe_float(outcome_6h.get("peak_market_cap_usd"))
                item["alert_peak_market_cap_ts_6h"] = int(outcome_6h.get("peak_market_cap_ts") or 0)
                item["alert_gain_pct_6h"] = safe_float(outcome_6h.get("gain_pct"))
                item["alert_outcome_status_6h"] = str(outcome_6h.get("status") or "")
                item["alert_outcome_success_6h"] = bool(outcome_6h.get("success"))
                item["alert_window_end_ts_6h"] = int(outcome_6h.get("window_end_ts") or 0)
                item["alert_gold_dog_status_6h"] = str(outcome_6h.get("gold_dog_status") or "")
        enriched.append(item)
    return enriched


def _enrich_snapshot_item_with_cached_holder_context(
    *,
    item: dict[str, Any],
    current_ts: int,
) -> dict[str, Any]:
    if item.get("holder_count") not in (None, ""):
        return dict(item)
    token_address = str(item.get("token_address") or "").strip()
    if not token_address:
        return dict(item)
    enriched = enrich_rows_with_cached_debot(
        [dict(item)],
        chain="eth",
        token_key="token_address",
        now_ts=current_ts,
    )
    if not enriched:
        return dict(item)
    return dict(enriched[0])


def _persist_live_board_snapshot(
    *,
    store: DexscreenStore,
    item: dict[str, Any],
    pair_address: str,
    current_ts: int,
) -> None:
    item = _enrich_snapshot_item_with_cached_holder_context(item=item, current_ts=current_ts)
    price_usd = safe_float(item.get("price_usd") or item.get("current_price_usd"))
    token_address = str(item.get("token_address") or "").strip()
    if not token_address or price_usd <= 0:
        return
    ts = _trigger_ts_from_board_row(item, fallback_ts=current_ts)
    market_cap_usd = safe_float(item.get("market_cap_usd"))
    raw = {
        "source": "live_board",
        "source_tags": item.get("source_tags") or [],
        "report_gate_source": item.get("report_gate_source") or "",
        "forward_audit_action": item.get("forward_audit_action") or "",
    }
    for field in DEBOT_CACHE_FIELDS:
        if field in item and item.get(field) not in (None, ""):
            value = item.get(field)
            if field in {"kols", "kol_hold_count", "holder_count", "smart_wallet_count", "report_priority_score"}:
                raw[field] = safe_int(value)
            else:
                raw[field] = value
    store.insert_snapshot(
        pool_address=pair_address,
        ts=ts,
        token_address=token_address,
        symbol=str(item.get("symbol") or "?"),
        token_name=str(item.get("name") or item.get("token_name") or item.get("symbol") or "?"),
        price_usd=price_usd,
        market_cap_usd=market_cap_usd or None,
        fdv_usd=safe_float(item.get("fdv_usd")) or market_cap_usd or None,
        liquidity_usd=safe_float(item.get("liquidity_usd")) or None,
        volume_m5_usd=safe_float(item.get("volume_m5_usd")) or None,
        volume_h1_usd=safe_float(item.get("volume_h1_usd")) or None,
        price_change_m5_pct=safe_float(item.get("m5_change_pct")),
        price_change_h1_pct=safe_float(item.get("h1_change_pct")),
        price_change_h6_pct=safe_float(item.get("h6_change_pct")),
        tx_buys_m5=safe_int(item.get("m5_buys") or item.get("tx_buys_m5")),
        tx_sells_m5=safe_int(item.get("m5_sells") or item.get("tx_sells_m5")),
        normalized_total_supply=None,
        raw=raw,
    )


def fetch_json(session: requests.Session, url: str) -> Any:
    response = session.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def fetch_json_or_default(
    session: requests.Session,
    url: str,
    *,
    default: Any,
    warnings: list[str] | None = None,
) -> Any:
    try:
        return fetch_json(session, url)
    except requests.RequestException as exc:
        if warnings is not None:
            warnings.append(f"{url}: {exc}")
        return default


def choose_pair_address(row: dict[str, Any], token_pairs: list[dict[str, Any]] | None) -> str:
    existing = str(row.get("pair_address") or "").strip()
    if existing:
        return existing
    candidates = token_pairs or []
    if not candidates:
        return ""
    best = max(candidates, key=lambda item: (safe_float(((item.get("liquidity") or {}).get("usd"))), safe_float(((item.get("volume") or {}).get("m5")))))
    return str(best.get("pairAddress") or "")


def _parse_utc_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _x_ca_search_queries(row: dict[str, Any], summary: dict[str, Any]) -> list[str]:
    contract = str(row.get("token_address") or "").strip().lower()
    if not contract:
        return []
    trigger_time = _parse_utc_datetime(summary.get("alert_time_utc"))
    queries: list[str] = []
    if trigger_time is not None:
        window_start = trigger_time - timedelta(hours=6)
        window_end = trigger_time + timedelta(minutes=30)
        queries.append(
            f"{contract} since_time:{int(window_start.timestamp())} until_time:{int(window_end.timestamp())}"
        )
        pacific_date = trigger_time.astimezone(ZoneInfo("America/Los_Angeles")).date()
        first_date = min(trigger_time.date(), pacific_date)
        last_date = max(trigger_time.date(), pacific_date) + timedelta(days=1)
        queries.append(f"{contract} since:{first_date.isoformat()} until:{last_date.isoformat()}")
    queries.append(contract)
    symbol = str(row.get("symbol") or "").strip()
    if symbol:
        queries.append(f"${symbol} {contract}")
    return list(dict.fromkeys(queries))


def _x_narrative_search_queries(row: dict[str, Any], summary: dict[str, Any]) -> list[str]:
    name = str(row.get("name") or "").strip()
    symbol = str(row.get("symbol") or "").strip()
    trigger_time = _parse_utc_datetime(summary.get("alert_time_utc"))
    if not trigger_time:
        return []
    window_start = trigger_time - timedelta(hours=6)
    window_end = trigger_time + timedelta(minutes=30)
    time_filter = f"since_time:{int(window_start.timestamp())} until_time:{int(window_end.timestamp())}"
    queries: list[str] = []
    if name and name != symbol:
        queries.append(f'"{name}" {time_filter}')
    if symbol and name:
        queries.append(f'${symbol} "{name}" {time_filter}')
    if symbol and len(symbol) >= 3:
        queries.append(f'${symbol} "Matt Furie" {time_filter}' if symbol.upper() == "SPIKE" else f'${symbol} {time_filter}')
    return list(dict.fromkeys(queries))


def _article_matches_project(row: dict[str, Any], text_lower: str) -> bool:
    name = str(row.get("name") or "").strip().lower()
    symbol = str(row.get("symbol") or "").strip().lower()
    if name and name in text_lower:
        return True
    if symbol and len(symbol) >= 3:
        if f"${symbol}" in text_lower:
            return True
        return bool(re.search(rf"\b{re.escape(symbol)}\b", text_lower))
    return False


def _x_status_from_links(links: list[Any]) -> tuple[str, str, str]:
    for raw in links:
        match = X_STATUS_PATH_RE.match(str(raw or ""))
        if not match:
            continue
        handle, status_id = match.groups()
        if handle.lower() in {"i", "search"}:
            continue
        return handle, status_id, f"https://x.com/{handle}/status/{status_id}"
    return "", "", ""


def _trim_prefetch_text(value: Any, limit: int = 700) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit]


def _load_x_browser_cookies() -> list[dict[str, Any]]:
    try:
        import browser_cookie3  # type: ignore
    except Exception:
        return []

    cookies: list[Any] = []
    for loader_name in ("chrome", "chromium"):
        loader = getattr(browser_cookie3, loader_name, None)
        if loader is None:
            continue
        for domain in (".x.com", ".twitter.com"):
            try:
                cookies.extend(list(loader(domain_name=domain)))
            except Exception:
                continue

    now = time.time()
    seen: set[tuple[str, str, str]] = set()
    playwright_cookies: list[dict[str, Any]] = []
    for cookie in cookies:
        name = str(getattr(cookie, "name", "") or "")
        value = str(getattr(cookie, "value", "") or "")
        domain = str(getattr(cookie, "domain", "") or "")
        path = str(getattr(cookie, "path", "") or "/")
        expires = getattr(cookie, "expires", None)
        if not name or not value or not domain:
            continue
        if expires and float(expires) < now:
            continue
        key = (domain, path, name)
        if key in seen:
            continue
        seen.add(key)
        item: dict[str, Any] = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": path,
            "secure": bool(getattr(cookie, "secure", False)),
        }
        if expires:
            item["expires"] = float(expires)
        playwright_cookies.append(item)
    return playwright_cookies


def _enrich_x_status(session: requests.Session, handle: str, status_id: str, *, timeout: float) -> dict[str, Any]:
    if not handle or not status_id:
        return {}
    url = f"https://api.fxtwitter.com/{handle}/status/{status_id}"
    try:
        response = session.get(url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return {"fxtwitter_url": url, "fxtwitter_error": str(exc)[:180]}
    tweet = payload.get("tweet") if isinstance(payload, dict) else {}
    if not isinstance(tweet, dict):
        return {"fxtwitter_url": url, "fxtwitter_error": "missing_tweet"}
    author = tweet.get("author") if isinstance(tweet.get("author"), dict) else {}
    return {
        "fxtwitter_url": url,
        "created_at": tweet.get("created_at") or "",
        "text": _trim_prefetch_text(tweet.get("text")),
        "author_screen_name": author.get("screen_name") or handle,
        "author_name": author.get("name") or "",
        "author_followers": safe_int(author.get("followers") or author.get("followers_count")),
        "author_verified": bool(author.get("verified")),
    }


def prefetch_x_ca_evidence(
    row: dict[str, Any],
    summary: dict[str, Any],
    *,
    timeout_sec: int = DEFAULT_X_PREFETCH_TIMEOUT_SEC,
    max_results: int = DEFAULT_X_PREFETCH_MAX_RESULTS,
) -> dict[str, Any]:
    """Best-effort authenticated X search for same-day exact-CA distribution candidates."""
    contract = str(row.get("token_address") or "").strip().lower()
    if not contract:
        return {"status": "skipped", "reason": "missing_contract", "results": []}
    if timeout_sec <= 0 or str(os.environ.get("DEXSCREEN_DISABLE_X_PREFETCH") or "").lower() in {"1", "true", "yes"}:
        return {"status": "disabled", "results": []}

    started = time.monotonic()
    deadline = started + max(4, timeout_sec)
    ca_queries = _x_ca_search_queries(row, summary)
    narrative_queries = _x_narrative_search_queries(row, summary)
    queries = list(dict.fromkeys(ca_queries[:1] + narrative_queries[:2] + ca_queries[1:3]))[:5]
    evidence: dict[str, Any] = {
        "status": "running",
        "source": "parent_authenticated_x_search",
        "generated_at_utc": iso_now(),
        "contract_lower": contract,
        "queries": queries,
        "results": [],
    }

    cookies = _load_x_browser_cookies()
    evidence["cookie_count"] = len(cookies)
    if not cookies:
        evidence["status"] = "no_x_cookies"
        return evidence

    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception as exc:
        evidence["status"] = "playwright_unavailable"
        evidence["error"] = str(exc)[:240]
        return evidence

    seen_status_ids: set[str] = set()
    session = requests.Session()
    session.headers.update({"User-Agent": API_USER_AGENT, "Accept": "application/json"})
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(locale="en-US")
            context.add_cookies(cookies)

            def route_handler(route: Any) -> None:
                if route.request.resource_type in {"image", "media", "font"}:
                    route.abort()
                else:
                    route.continue_()

            try:
                context.route("**/*", route_handler)
            except Exception:
                pass
            page = context.new_page()
            for query in queries:
                if len(evidence["results"]) >= max_results or time.monotonic() > deadline - 4:
                    break
                url = f"https://x.com/search?q={quote(query)}&src=typed_query&f=live"
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=12000)
                    page.wait_for_timeout(max(1200, min(4200, int((deadline - time.monotonic()) * 1000))))
                    articles = page.evaluate(
                        """() => Array.from(document.querySelectorAll('article')).slice(0, 12).map(el => ({
                            text: el.innerText,
                            links: Array.from(el.querySelectorAll('a')).map(a => a.getAttribute('href')),
                            times: Array.from(el.querySelectorAll('time')).map(t => t.getAttribute('datetime'))
                        }))"""
                    )
                except Exception as exc:
                    evidence.setdefault("query_errors", []).append({"query": query, "error": str(exc)[:180]})
                    continue
                for article in articles or []:
                    article_text = _trim_prefetch_text(article.get("text") if isinstance(article, dict) else "")
                    text_lower = article_text.lower()
                    matches_contract = contract in text_lower
                    if not matches_contract and not _article_matches_project(row, text_lower):
                        continue
                    found_contracts = {match.lower() for match in TOKEN_RE.findall(article_text)}
                    contract_mismatch = bool(found_contracts and contract not in found_contracts)
                    links = article.get("links") if isinstance(article, dict) else []
                    handle, status_id, status_url = _x_status_from_links(links if isinstance(links, list) else [])
                    if not status_id or status_id in seen_status_ids:
                        continue
                    seen_status_ids.add(status_id)
                    classification_hint = (
                        "rejected_contract_mismatch"
                        if contract_mismatch and not matches_contract
                        else "CA_call/distribution_candidate"
                        if matches_contract
                        else "narrative_driver_candidate"
                    )
                    result = {
                        "classification_hint": classification_hint,
                        "query": query,
                        "status_url": status_url,
                        "handle": handle,
                        "status_id": status_id,
                        "article_time": (article.get("times") or [""])[0] if isinstance(article, dict) else "",
                        "article_text": article_text,
                    }
                    if time.monotonic() < deadline - 2:
                        result.update(_enrich_x_status(session, handle, status_id, timeout=5))
                    evidence["results"].append(result)
                    if len(evidence["results"]) >= max_results:
                        break
            browser.close()
    except Exception as exc:
        evidence["status"] = "error"
        evidence["error"] = str(exc)[:240]
        return evidence

    evidence["status"] = "ok" if evidence["results"] else "empty"
    evidence["elapsed_sec"] = round(time.monotonic() - started, 2)
    return evidence


def _pair_for_report(pair_payload: Any) -> dict[str, Any]:
    if isinstance(pair_payload, dict):
        pair = pair_payload.get("pair")
        if isinstance(pair, dict):
            return pair
        pairs = pair_payload.get("pairs")
        if isinstance(pairs, list) and pairs and isinstance(pairs[0], dict):
            return pairs[0]
    if isinstance(pair_payload, list) and pair_payload and isinstance(pair_payload[0], dict):
        return pair_payload[0]
    return {}


def _parse_prefetch_time(result: dict[str, Any]) -> datetime | None:
    parsed = _parse_utc_datetime(result.get("article_time"))
    if parsed is not None:
        return parsed
    created_at = str(result.get("created_at") or "").strip()
    if not created_at:
        return None
    try:
        parsed = parsedate_to_datetime(created_at)
    except Exception:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _prefetch_result_text(result: dict[str, Any]) -> str:
    return _trim_prefetch_text(result.get("text") or result.get("article_text"), limit=320)


def _prefetch_result_is_low_signal(result: dict[str, Any]) -> bool:
    text = _prefetch_result_text(result).lower()
    handle = str(result.get("author_screen_name") or result.get("handle") or "").lower()
    low_signal_patterns = (
        "ai summary",
        "automated by",
        "quick swap",
        "check chart",
        "signal:",
        "gmgn.ai",
        "okai.hk",
        "swapped ",
        "age:",
        "volumebuy",
        "volumsell",
    )
    low_signal_handles = {
        "bsckolscanner",
        "dexsignals",
        "movebitcna",
    }
    return handle in low_signal_handles or any(pattern in text for pattern in low_signal_patterns)


def _prefetch_narrative_text(results: list[dict[str, Any]]) -> str:
    narrative_re = re.compile(
        r"erc-?69|standard|标准|实验性|meme token|vitalik|v神|0\.69|parody|truth\s*terminal|"
        r"\bai\b|furie|character|news|recovery|refund|donation|listing|hack|launchpad",
        re.I,
    )
    for result in results:
        text = _prefetch_result_text(result)
        if _prefetch_result_is_low_signal(result):
            continue
        if narrative_re.search(text):
            return text
    return ""


def _format_prefetch_actor(result: dict[str, Any]) -> str:
    handle = str(result.get("author_screen_name") or result.get("handle") or "?").strip()
    followers = safe_int(result.get("author_followers"))
    suffix = f" / {followers} followers" if followers else ""
    return f"@{handle}{suffix}"


def build_prefetch_fallback_report(
    row: dict[str, Any],
    summary: dict[str, Any],
    pair_payload: Any,
    x_ca_prefetch: dict[str, Any],
    *,
    reason: str,
) -> str:
    trigger_time = _parse_utc_datetime(summary.get("alert_time_utc"))
    results_raw = x_ca_prefetch.get("results") if isinstance(x_ca_prefetch, dict) else []
    results = [item for item in results_raw if isinstance(item, dict)]
    before_t0: list[dict[str, Any]] = []
    after_t0: list[dict[str, Any]] = []
    for result in results:
        when = _parse_prefetch_time(result)
        if trigger_time is not None and when is not None and when <= trigger_time + timedelta(minutes=30):
            before_t0.append(result)
        else:
            after_t0.append(result)
    ca_results = [
        item
        for item in before_t0
        if str(item.get("classification_hint") or "").startswith("CA_call")
        or str(row.get("token_address") or "").strip().lower() in _prefetch_result_text(item).lower()
    ]
    trusted_ca_results = [item for item in ca_results if not _prefetch_result_is_low_signal(item)]
    narrative_candidates = [
        item
        for item in (before_t0 or results[:3])
        if not str(item.get("classification_hint") or "").startswith("rejected")
    ]
    tradable_results = trusted_ca_results or ca_results or narrative_candidates or results[:3]
    narrative = _prefetch_narrative_text(narrative_candidates)
    has_narrative = bool(narrative)
    has_distribution = bool(trusted_ca_results)
    alert = "ENTER_SMALL" if has_narrative and has_distribution else "WATCH"
    action_text = (
        "T0 小仓优先，若当前已远离 T0 或 h1 走弱则降级 WATCH"
        if alert == "ENTER_SMALL"
        else "T0 不进场，继续找真实叙事或等待二次扩散确认"
    )
    pair = _pair_for_report(pair_payload)
    liquidity = safe_float((pair.get("liquidity") or {}).get("usd"))
    market_cap = safe_float(pair.get("marketCap") or pair.get("fdv"))
    price_change = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
    token = str(row.get("token_address") or "").strip()
    lines = [
        (
            f"ALERT: {alert} | 情绪触发点 = {narrative or '未能在预取文本中抽出真实叙事'} | "
            f"传播路径 = {', '.join(_format_prefetch_actor(item) for item in tradable_results[:3]) or '无'} 精确 CA 传播 | "
            f"交易动作 = {action_text}"
        ),
        f"# {row.get('symbol') or '?'} 快速警报报告",
        "",
        f"- agent_status: `{reason}`，已用父进程 authenticated X search 兜底；这不是 launch plumbing 报告。",
        f"- T0: `{summary.get('alert_time_utc')}`；contract: `{token}`。",
        f"- 当前 Dex 快照: MC/FDV `${market_cap:,.0f}`，流动性 `${liquidity:,.0f}`，m5 `{price_change.get('m5')}`%，h1 `{price_change.get('h1')}`%，h6 `{price_change.get('h6')}`%。",
        "- 叙事判定: `narrative_driver/direct_catalyst` 来自同日传播文本里的真实概念；不是 pairCreatedAt、Dex profile、官网 CA 或官方 now live。",
        "- 传播判定: `CA_call/distribution` 来自 T0 前后精确 CA 帖；CA 帖本身不是叙事，只证明叙事进入可交易人群。",
        "",
        "## 关键证据",
    ]
    for result in tradable_results[:6]:
        when = _parse_prefetch_time(result)
        when_text = when.isoformat(timespec="seconds") if when else str(result.get("article_time") or result.get("created_at") or "?")
        label = "CA_call/distribution" if trigger_time is None or (when and when <= trigger_time + timedelta(minutes=30)) else "CA_same_day_amplifier"
        lines.append(
            f"- `{when_text}` `{label}` {_format_prefetch_actor(result)}: {_prefetch_result_text(result)} "
            f"({result.get('status_url') or result.get('fxtwitter_url') or 'no_url'})"
        )
    if after_t0:
        lines.append("")
        lines.append("## T0 后放大")
        for result in after_t0[:3]:
            when = _parse_prefetch_time(result)
            when_text = when.isoformat(timespec="seconds") if when else str(result.get("article_time") or result.get("created_at") or "?")
            lines.append(f"- `{when_text}` `CA_same_day_amplifier` {_format_prefetch_actor(result)}: {_prefetch_result_text(result)}")
    lines.extend(
        [
            "",
            "## 交易规则",
            "- 只有 `真实叙事 + T0 前可交易扩散 + 盘口未失效` 同时成立才允许 `ENTER_SMALL`。",
            "- 失效条件: T0 后传播断档、跌回启动前 MC/关键均线、或后续证据显示只是官方自发射/机器人刷屏。",
            "- 后续长报告可补官网/合约/官方帖，但监控报警不应等待长报告完成。",
        ]
    )
    return "\n".join(lines)


def build_report_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "alert_time_utc": row.get("latest_event_time") or iso_now(),
        "event_type": row.get("latest_event_type") or row.get("primary_source") or "live",
        "event_source": ",".join(row.get("source_tags") or []),
        "report_eligible": row_is_alert_eligible(row),
        "report_gate_source": str(row.get("report_gate_source") or ""),
        "report_gate_hits": report_gate_hits(row),
        "report_gate": row.get("report_gate") if isinstance(row.get("report_gate"), dict) else {},
        "market_cap_usd": safe_float(row.get("market_cap_usd")),
        "liquidity_usd": safe_float(row.get("liquidity_usd")),
        "m5_change_pct": safe_float(row.get("m5_change_pct")),
        "initial_m5_change_pct": safe_float(row.get("initial_m5_change_pct")),
        "initial_m5_buys": safe_int(row.get("initial_m5_buys")),
        "initial_capture_time": str(row.get("initial_capture_time") or ""),
        "h1_change_pct": safe_float(row.get("h1_change_pct")),
        "h6_change_pct": safe_float(row.get("h6_change_pct")),
        "one_minute_diff_pct": safe_float(row.get("one_minute_diff_pct")),
        "m5_buys": safe_int(row.get("m5_buys")),
        "m5_sells": safe_int(row.get("m5_sells")),
        "boost_amount": safe_int(row.get("boost_amount")),
        "boost_total_amount": safe_int(row.get("boost_total_amount")),
        "kols": safe_int(row.get("kols")),
        "kol_hold_count": safe_int(row.get("kol_hold_count")),
        "smart_wallet_count": safe_int(row.get("smart_wallet_count")),
        "report_priority_score": safe_int(row.get("report_priority_score")),
        "description": str(row.get("description") or "").strip(),
        "board_sources": row.get("source_tags") or [],
        "debot_url": row.get("debot_url") or "",
        "dex_url": row.get("url") or "",
    }


def _pair_payload_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "pair": {
            "liquidity": {"usd": safe_float(row.get("liquidity_usd"))},
            "marketCap": safe_float(row.get("market_cap_usd")),
            "fdv": safe_float(row.get("market_cap_usd")),
            "priceChange": {
                "m5": safe_float(row.get("m5_change_pct")),
                "h1": safe_float(row.get("h1_change_pct")),
                "h6": safe_float(row.get("h6_change_pct")),
            },
        }
    }


def _report_event_source(summary: dict[str, Any]) -> str:
    gate_source = _resolved_report_gate_source(summary)
    if gate_source == "dex_ignition":
        return "DexScreener ETH 5m ignition hard gate"
    if gate_source == "dex_ignition_precision":
        return "DexScreener ETH 5m ignition precision gate"
    if gate_source == "dex_ignition_precision_capture":
        return "DexScreener ETH 5m ignition precision capture gate"
    if gate_source == "dex_mover_1m":
        return "DexScreener ETH 1m mover fast gate"
    return gate_source or "live monitor gate"


def _report_gate_description(summary: dict[str, Any]) -> str:
    gate_source = _resolved_report_gate_source(summary)
    if gate_source == "dex_ignition_precision":
        return (
            f"precision_gate: liquidity.usd >= {DEFAULT_PRECISION_IGNITION_MIN_LIQUIDITY}; "
            f"marketCap/fdv <= {DEFAULT_PRECISION_IGNITION_MAX_MARKET_CAP}; "
            f"(priceChange.m5 >= {DEFAULT_PRECISION_IGNITION_MIN_M5_CHANGE} OR "
            f"one_minute_diff_pct >= {DEFAULT_PRECISION_IGNITION_MIN_1M_DIFF}); "
            f"txns.m5.buys >= {DEFAULT_PRECISION_IGNITION_MIN_M5_BUYS}; "
            f"kols >= {DEFAULT_PRECISION_IGNITION_MIN_KOLS}"
        )
    if gate_source == "dex_ignition_precision_capture":
        return (
            f"precision_capture_gate: liquidity.usd >= {DEFAULT_PRECISION_CAPTURE_MIN_LIQUIDITY}; "
            f"marketCap/fdv <= {DEFAULT_PRECISION_CAPTURE_MAX_MARKET_CAP}; "
            f"{DEFAULT_PRECISION_CAPTURE_MIN_M5_CHANGE} <= priceChange.m5 < {DEFAULT_PRECISION_CAPTURE_MAX_M5_CHANGE}; "
            f"txns.m5.buys >= {DEFAULT_PRECISION_CAPTURE_MIN_M5_BUYS}; "
            f"kols >= {DEFAULT_PRECISION_CAPTURE_MIN_KOLS}"
        )
    if gate_source == "dex_mover_1m":
        return (
            f"fast_gate: one_minute_diff_pct >= {DEFAULT_FAST_MOVER_MIN_1M_DIFF}, "
            f"priceChange.m5 >= {DEFAULT_FAST_MOVER_MIN_M5_CHANGE}, "
            f"txns.m5.buys >= {DEFAULT_FAST_MOVER_MIN_M5_BUYS}, "
            f"or strong >= {DEFAULT_FAST_MOVER_STRONG_1M_DIFF}; liquidity.usd >= {DEFAULT_FAST_MOVER_MIN_LIQUIDITY}; "
            f"marketCap/fdv >= {DEFAULT_FAST_MOVER_MIN_MARKET_CAP}; requires wallet signal unless strong"
        )
    return "hard_gate: liquidity.usd >= 5000, priceChange.m5 > 15, marketCap/fdv >= 10000, txns.m5.buys >= 2"


def _resolved_report_gate_source(summary: dict[str, Any]) -> str:
    gate_source = str(summary.get("report_gate_source") or "").strip()
    if gate_source:
        return gate_source
    event_type = str(summary.get("event_type") or "").strip().lower()
    if "ignition" in event_type:
        return "dex_ignition"
    if "mover" in event_type:
        return "dex_mover_1m"
    return ""


def _collect_dex_official_urls(pair_payload: Any, token_pairs: Any) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()

    def add_url(value: Any) -> None:
        url = str(value or "").strip()
        if url and url not in seen:
            seen.add(url)
            urls.append(url)

    def collect_from_pair(pair: Any) -> None:
        if not isinstance(pair, dict):
            return
        info = pair.get("info")
        if not isinstance(info, dict):
            return
        for website in info.get("websites") or []:
            if isinstance(website, dict):
                add_url(website.get("url"))
        for social in info.get("socials") or []:
            if isinstance(social, dict):
                add_url(social.get("url"))

    if isinstance(pair_payload, dict):
        collect_from_pair(pair_payload.get("pair"))
        for pair in pair_payload.get("pairs") or []:
            collect_from_pair(pair)
    elif isinstance(pair_payload, list):
        for pair in pair_payload:
            collect_from_pair(pair)
    if isinstance(token_pairs, list):
        for pair in token_pairs:
            collect_from_pair(pair)
    elif isinstance(token_pairs, dict):
        collect_from_pair(token_pairs)
        for pair in token_pairs.get("pairs") or []:
            collect_from_pair(pair)
    return urls


def build_report_prompt(
    row: dict[str, Any],
    summary: dict[str, Any],
    pair_payload: Any,
    token_pairs: Any,
    orders_payload: Any,
    x_ca_prefetch: Any | None = None,
) -> str:
    trigger_time = str(summary.get("alert_time_utc") or iso_now())
    trigger_date_utc = trigger_time[:10] if len(trigger_time) >= 10 else "UNKNOWN"
    contract_raw = str(row.get("token_address") or "").strip()
    contract_lower = contract_raw.lower()
    contract_short = contract_lower[:10] if contract_lower else ""
    contract_fragment = contract_lower[2:10] if contract_lower.startswith("0x") else contract_lower[:8]
    dex_official_urls = _collect_dex_official_urls(pair_payload, token_pairs)
    x_ca_prefetch_payload = x_ca_prefetch if isinstance(x_ca_prefetch, dict) else {"status": "not_run", "results": []}
    report_gate_source = _resolved_report_gate_source(summary)
    report_event_source = _report_event_source(summary)
    report_gate_description = _report_gate_description(summary)
    trigger_date_us_pacific = "UNKNOWN"
    trigger_date_us_pacific_en = "UNKNOWN"
    try:
        parsed_trigger = datetime.fromisoformat(trigger_time.replace("Z", "+00:00"))
        trigger_date_en = f"{parsed_trigger.strftime('%B')} {parsed_trigger.day}, {parsed_trigger.year}"
        parsed_trigger_pacific = parsed_trigger.astimezone(ZoneInfo("America/Los_Angeles"))
        trigger_date_us_pacific = parsed_trigger_pacific.date().isoformat()
        trigger_date_us_pacific_en = (
            f"{parsed_trigger_pacific.strftime('%B')} {parsed_trigger_pacific.day}, {parsed_trigger_pacific.year}"
        )
    except ValueError:
        trigger_date_en = "UNKNOWN"
    return f"""你是 ETH meme 币异动叙事调查 agent。请对下面 token 生成一份交易警报 Markdown 短报告，只输出最终 Markdown，不要输出解释过程。

token:
- chain: ethereum
- symbol: {row.get('symbol') or '?'}
- name: {row.get('name') or row.get('symbol') or '?'}
- contract: {contract_raw}
- contract_lower: {contract_lower}
- contract_short: {contract_short}
- contract_fragment: {contract_fragment}
- dex_url: {row.get('url') or ''}
- debot_url: {row.get('debot_url') or ''}
- dex_profile_official_urls: {json.dumps(dex_official_urls, ensure_ascii=False)}

监控触发:
- event_type: {summary.get('event_type')}
- event_time_utc: {trigger_time}
- event_date_utc: {trigger_date_utc}
- event_date_search_text: {trigger_date_en}
- event_date_us_pacific: {trigger_date_us_pacific}
- event_date_us_pacific_search_text: {trigger_date_us_pacific_en}
- event_source: {report_event_source}
- context_sources: {summary.get('event_source')}
- report_eligible: {summary.get('report_eligible')}
- report_gate_source: {report_gate_source}
- report_gate_hits: {json.dumps(summary.get('report_gate_hits') or [], ensure_ascii=False)}
- {report_gate_description}
- report_gate: {json.dumps(summary.get('report_gate') or {}, ensure_ascii=False)}
- status: live
- market_cap_at_alert: {summary.get('market_cap_usd')}
- liquidity_at_alert: {summary.get('liquidity_usd')}
- m5_change_pct: {summary.get('m5_change_pct')}
- h1_change_pct: {summary.get('h1_change_pct')}
- h6_change_pct: {summary.get('h6_change_pct')}
- one_minute_diff_pct: {summary.get('one_minute_diff_pct')}
- txns_m5_buys: {summary.get('m5_buys')}
- txns_m5_sells: {summary.get('m5_sells')}
- boost_amount: {summary.get('boost_amount')}
- boost_total_amount: {summary.get('boost_total_amount')}
- kols: {summary.get('kols')}
- kol_hold_count: {summary.get('kol_hold_count')}
- smart_wallet_count: {summary.get('smart_wallet_count')}
- report_priority_score: {summary.get('report_priority_score')}
- description: {summary.get('description')}

已注入 Dex / board 数据（必须直接使用）:
## board_summary.json
```json
{json.dumps(summary, ensure_ascii=False, indent=2)}
```

## dex_pair_current.json
```json
{json.dumps(pair_payload, ensure_ascii=False, indent=2)}
```

## dex_tokens_current.json
```json
{json.dumps(token_pairs, ensure_ascii=False, indent=2)}
```

## dex_orders_current.json
```json
{json.dumps(orders_payload, ensure_ascii=False, indent=2)}
```

## x_ca_search_prefetch.json
父进程已尽量用本机登录态做 authenticated X search，先按 T0-6h 到 T0+30m 搜索精确 CA；若 CA 命中不足，也补项目名/符号当日叙事候选。`CA_call/distribution_candidate` 只能证明传播，`narrative_driver_candidate` 只能证明叙事线索；两者要分开判断。`rejected_contract_mismatch` 是同名/旧 CA 污染，必须作为反证排除。但若含 T0 前精确 CA 帖，不能再写 `no CA call found within budget`。
```json
{json.dumps(x_ca_prefetch_payload, ensure_ascii=False, indent=2)}
```

执行边界:
- 不要读取本地额外文件，不要跑链上脚本，不要重新抓 Dex 之外的行情文件。
- 只搜索外部公开叙事：官方公告、交易所公告、新闻热点、X/KOL/社区、官网/TG/Discord 等公开来源。
- 第一性原理目标: 我们要赚钱，不是写历史。检测到起飞时，要在赚钱窗口内给出可执行警报；所有搜索都服务于“现在能不能进、为什么现在有人会继续买、错了在哪里止损”。
- 快速报警优先: 目标先在 90 秒内收敛主要方向，最多 120 行；先给可交易结论，长背景和完整审计不要写。
- 输出第一行必须是 `ALERT:`，取值只能是 `ENTER_SMALL` / `WATCH` / `AVOID`。第一行必须同时压缩给出 `情绪触发点 / 传播路径 / 交易动作`；只有 launch plumbing 时不能给 ENTER；没有真实叙事驱动或没有可交易扩散证据，默认 `WATCH` 或 `AVOID`。
- 第一行 `ALERT` 永远是 alert-time/T0 决策，不是当前复核决策。若 T0 已满足 `narrative_driver + CA_call/distribution + {report_event_source}`，第一行必须给 `ENTER_SMALL`；当前数小时后转弱只能写成 `当前复核: WATCH/AVOID` 或失效条件，不能反向覆盖 T0 警报。
- 进场三要素: `narrative_driver` 真实且当天有效；T0 前 0-6h 有第三方/KOL/社区/媒体把叙事和精确 CA 或新合约连起来；盘口在 T0 附近没有明显失效。三者缺一，不能给 `ENTER_SMALL`。
- 盘口项定义: `report_eligible=True` 且 `report_gate_source` 为 `dex_ignition`、`dex_ignition_precision` 或 `dex_mover_1m` 代表 T0 已触发监控硬门槛，应视为 alert-time 盘口 PASS；当前 Dex 快照只用于“当前复核”，不能把 T0 PASS 改判 FAIL。
- 12 分钟硬上限: 报告必须在 720 秒内完成；前 240 秒优先完成 CA-first 与核心叙事核验，最后 60 秒必须停止扩展搜索并输出结论。
- 前 90 秒必须 CA-first 搜索：精确合约、大小写合约、短 CA、符号+CA、名称+CA；没有完成 CA-first 前，不要泛搜老 IP/老叙事。
- 最多 12 个外部请求；每个 curl / web 请求必须设置 10-15 秒超时，任一入口超时或登录墙后立刻换备用入口并收敛。
- 叙事定义: 叙事是“市场在买什么概念、为什么有人会兴奋/转发/进场”的真实情绪触发点，不是 K 线形态、pairCreatedAt、Dex tokenProfile、官方创建账号、官网写 CA、官方说 now live 这些发射流程。
- launch plumbing 反例: `pairCreatedAt / tokenProfile / 官方 now live / 官网 CA` 只能作为 baseline/timeline，不能写成直接催化；CA call 是扩散证据，不是叙事本体。必须先抽出 `narrative_driver`，再判断是谁把它扩散到可交易人群。
- 交易失败反例: “新池创建所以涨”“官方发 CA 所以涨”“Dex profile approved 所以涨”“某账号贴 CA 所以涨”都不是合格叙事。合格句式必须像: `情绪触发点 = 市场在买 <具体概念/新闻/名人/AI梗/IP重包装>; 传播路径 = <谁在 T0 前后把该概念和精确 CA 传给交易人群>; 交易动作 = <ENTER_SMALL/WATCH/AVOID + 原因>`。
- 禁止整页输出 HTML/JS/JSON；不能直接 `curl 官网` 后打印。所有 curl 必须用 `curl -sL --max-time 12`，并且对官网/搜索页/大 JSON 立刻接 `| rg -i '({contract_fragment}|{contract_lower}|ca|contract|twitter|x.com|telegram|github|live|launch|migrated|relaunch|standard|ai|truth|terminal|vitalik|parody|meme|news|official|listing|hack|donation|refund|celebrity)' | head -80`；若要看首页只能 `| head -c 6000`。
- 强制收敛条件: 发现真实叙事驱动 + T0 前 0-6h 可交易扩散证据（第三方/KOL/社区/媒体贴精确 CA 或明确关联新合约），立刻停止扩展搜索并输出；不要为了“再确认”继续打开大页面。只有官方自发射证据时不能触发收敛，必须继续找叙事本体或写明未找到。
- 优先使用 `x_ca_search_prefetch.json` 里的 status_url/status_id，然后用 api.fxtwitter.com/api.vxtwitter.com 复核正文、发布时间、作者；预取结果可能是传播证据候选或叙事候选，必须按 `classification_hint` 分开使用。
- 如果 `x_ca_search_prefetch.json` status=ok 且 results 里已有 T0 前精确 CA 帖，并且帖文含真实叙事关键词（例如 standard/标准/实验性/新闻/名人/IP/AI/恢复/捐赠等），立即收敛输出；最多只补 1-2 个 status API，不再泛搜官网/旧背景。
- 不要反复打开 X search 登录页；`x.com/search` 登录页、搜索页空结果、`r.jina.ai/http://x.com/search...` 或双重 `r.jina.ai/http://r.jina.ai/http://...` 都不是证据，不能计入外部请求；如果 X search 返回登录页，改用预取 status_url、官方 profile、status id、api.fxtwitter.com、api.vxtwitter.com、r.jina.ai 读取 profile/TG/官网。
- Dex profile 官方入口优先: 必须先核验 `dex_profile_official_urls` 里的 website/socials。搜索出来的同名站点/账号不是官方证据，除非它们来自 Dex profile 或明确包含精确 CA。
- 防同名搜索污染: 若同名 X/TG/官网与 Dex profile URL 不一致，或站内精确 CA 不匹配，必须标 `rejected`，不能替换官方入口。SPIKE 校准反例: `spikefurie_eth` / `spikefurie.fun` 这类同名结果如果不是 Dex profile 入口且精确 CA 不匹配，要写成 rejected。
- Dex 官方 X 强制核验: 对 Dex profile 里的 X handle，必须先执行原始 HTML 抽取: `curl -sL --max-time 12 -A 'Mozilla/5.0' 'https://x.com/<handle>' | rg -o 'pinned_tweet_ids_str[^]]+|statuses_count[^,]+|created_at[^,]+|followers_count[^,]+'`。若原始初始态含 `pinned_tweet_ids_str` / `statuses_count`，必须以初始态为准，继续打开 `https://api.fxtwitter.com/<handle>/status/<tweet_id>` 或 `https://api.vxtwitter.com/<handle>/status/<tweet_id>` 核验正文与 created_at。
- `https://r.jina.ai/http://x.com/<handle>` 只能作备用；如果 r.jina 显示 `hasn’t posted`，但未核验原始 x.com 初始态，必须标 `X_status_unresolved`，不能写成“无公开时间线/无扩散”。
- Dex 官方 Telegram 强制核验: 对 Dex profile 里的 TG，必须打开 `https://t.me/s/<channel>`，提取 `tgme_widget_message_date` 的 datetime、首帖/置顶帖正文、是否含 Safeguard/verify/CA。
- 官方自发射判断: 若 T0 前 0-6h Dex 官方 X/TG/官网/Dex profile 出现 “LIVE on Ethereum / live on Ethereum / migrated / relaunch / now on-chain” 或首帖/置顶帖/官网 CA 与新池同步，只能标 `self_launch/baseline_only`。它能证明币是同日发射，不能单独解释“为什么突然拉”。必须继续找真实 `narrative_driver`，例如新热点/名人/新闻/AI 梗/旧 IP 情绪/社区 KOL 解释框架/媒体二次扩散。
- 第一轮并行搜索 4-6 个 query；第二轮对命中的结果并行打开核验。若预取已命中，跳过泛搜。
- 第一轮必须优先限定 event_date_utc / event_date_search_text 当天，并且先限定 CA / short CA，不要先泛搜旧叙事；旧叙事只能在当天线索找到后补背景。
- 若 event_date_utc 与 event_date_us_pacific 不同，必须两天都搜：UTC 日期用于核对公开源时间戳，美西/本机日期用于匹配用户说的“今天/昨天/424当天”。
- 搜索目标是回答“今天 T0 前 0-6h 谁在什么时候发布/确认/扩散了什么新信息，是否能解释 T0 附近上涨”；不能只说社区活跃、老币复活、纯 meme 轮动。
- 若线索发生在 T0 之后，只能标为放大因素，不能当作 T0 根因。

任务:
1. 把监控触发时刻定义为 T0 / alert-time。主问题是：在 T0 看到这个信号时，是否应该立刻报警 `ENTER_SMALL`，还是 `WATCH` / `AVOID`。
2. 先做“真实叙事扫描”：重点分析 event_date_utc 当天、T0-6h 到 T0+30m；寻找能带动别人情绪、转发、进场的新事件/新解释框架/热点映射。
3. 再做“盘口对齐窗口”：重点分析 T0-60m 到 T0+60m；若 T0+60m 尚未完整发生，要明确标注。
4. 先给出明确交易警报：必须同时给出 alert-time `ALERT:`、仓位建议、当前复核决策、失效条件；第一行和主结论以 alert-time 为准，当前复核只影响“现在还能不能追”。
5. 必须给 UTC 时间线、证据链接、MC/流动性变化、KOL 持仓信息，并区分 真实叙事 / 传播扩散 / 发射流程 / 旧背景 / 放大因素 / 反证。
6. Dex paid promo、profile update、community takeover、KOL 持仓都只能作为上下文或放大因素；本报告生成原因必须是 `{report_event_source}`，不能把其他上下文来源写成报告触发原因。

当日叙事搜索 SOP（必须按顺序执行）:
0. 12 分钟硬上限 / CA-first 协议:
   - 第 0 步先读 `x_ca_search_prefetch.json`: 若 status=ok 且 results 非空，先按 classification_hint 与 article_time/created_at 分类；`CA_call/distribution_candidate` 看传播，`narrative_driver_candidate` 看叙事，`rejected_contract_mismatch` 直接排除，二者不能混用。不要把“有人贴 CA”本身写成拉盘叙事。
   - 前 90 秒: 只搜 CA 直连证据。并行 query 必须包含 "{contract_raw}", "{contract_lower}", "{contract_short}", "{contract_fragment}", "${row.get('symbol') or '?'}" "{contract_lower}", "{row.get('name') or row.get('symbol') or '?'}" "{contract_lower}", site:x.com "{contract_lower}", site:t.me "{contract_lower}"。
   - 90-240 秒: 核验官方 X/TG/官网/Dex profile 与同日新包装，但只能把它们记为 baseline；同时抽取官网/官方帖/KOL 帖里的真实叙事关键词，回答“市场在买什么概念”。
   - 240-660 秒: 只允许补高命中查询，例如 叙事关键词+日期、叙事关键词+CA、官方 handle+叙事词、KOL/频道+CA；不要开新的泛搜分支。
   - 660-720 秒: 停止扩展，输出结论；如果没找到第三方/大号/社区在预算内贴出精确 CA，必须原文写 `no CA call found within budget`。
   - 一旦触发强制收敛条件，不需要等到 220 秒；直接写报告。报告可以短，但必须给出 `narrative_driver`、扩散证据、时间线、证据链接和 `no CA call found within budget`/CA call 状态。
   - 证据分类必须使用这些标签: `narrative_driver/direct_catalyst` = T0 前 0-6h 发生或被重新包装的真实情绪触发点；`CA_call/distribution` = 第三方/KOL/频道贴精确 CA，证明叙事进入可交易人群；`CA_same_day_amplifier` = T0 后或 T0 附近贴精确 CA；`self_launch/baseline_only` = 官方自建 X/TG/官网/Dex profile/新池同日上线；`old_background` = 旧 IP/旧链/旧公告。
   - 搜索 CA 时同时检查大小写、全小写、短 CA 和无 0x 片段；CA 精确命中优先级高于项目名命中。没有真实叙事驱动时，不能把 CA call、老 IP 背景、官方 now live 或新池历史写成直接催化。
1. 用完整 token name、symbol、官网文案里的核心名词，组合 event_date_utc 和 event_date_search_text 搜索。
   - 模板: "<token name>" "{trigger_date_utc}", "<token name>" "{trigger_date_en}", "<symbol>" "<token name>" "{trigger_date_utc}"。
   - 若 event_date_us_pacific != event_date_utc，再加本机/美西日期模板: "<token name>" "{trigger_date_us_pacific}", "<token name>" "{trigger_date_us_pacific_en}", "<symbol>" "<token name>" "{trigger_date_us_pacific}"。
   - 若名称映射到行业热点，再搜热点名 + 当天日期，例如 "<hot narrative>" "{trigger_date_utc}" / "<hot narrative>" "{trigger_date_en}"。
2. 用 site:x.com / 官方论坛 / 新闻站做定点搜索，优先找 T0 前 0-6h 的官方帖、论坛 proposal、媒体二次扩散。
   - X 取证不要只靠搜索引擎片段；优先打开官方 X profile/status。若 X 前端不给完整时间线，继续尝试 `https://r.jina.ai/http://x.com/<handle>`、`https://api.fxtwitter.com/<handle>`、`https://api.fxtwitter.com/<handle>/status/<tweet_id>`、`https://api.vxtwitter.com/<handle>/status/<tweet_id>`、publish.twitter.com oembed。
   - 如果 X profile 初始态暴露 `pinned_tweet_ids_str` / `statuses_count` / `created_at` / `followers_count`，必须打开 pinned status 核验正文与发布时间；tweet id 可用 snowflake 时间反推，作为辅助时间线但不能替代页面证据。
3. 每条证据必须标注发布时间，并标记:
   - direct_catalyst: T0 前 0-6h 的当天真实叙事事件/叙事重包装，可解释情绪与买盘；
   - distribution: T0 前 0-6h 的第三方/KOL/社区精确 CA 扩散，只能证明传播路径，不能替代叙事本体；
   - same_day_amplifier: T0 前后 30m 或 T0 后的当天扩散，只能解释续涨；
   - baseline_only: 新池创建、Dex profile、官方官网/社媒上线、官方 now live、官网 CA，只能作发射流程；
   - old_background: T0 前一天或更早，只能做背景；
   - rejected: 无时间戳、晚于 T0 却被误当根因、或与合约/叙事无关。
4. 如果 T0-60m 没有新公告，不要立刻判定“无催化”；必须继续检查 T0-6h 当天新闻/媒体 wrap/官方进展，因为二次扩散常常领先盘口数小时。
5. 如果 token 是“同名热点 / 捐赠税 / relief fund / 官方叙事映射币”，必须单独判断：它是官方资产，还是贴脸蹭热点的二级映射币。
6. 同日新包装/迁移/重发射扫描：如果项目名来自 old IP / old chain / 老官网 / 老 Telegram / 老合约，不能把旧材料直接当催化，也不能因此判定“无新叙事”。必须检查:
   - X 账号创建/置顶帖/首批帖，尤其是 “live on Ethereum / relaunch / migrated / official” 类措辞；
   - Telegram 频道创建/首帖/Safeguard 或社区入口上线时间；
   - 官网 last-modified、bundle 文件 last-modified、站内合约/链名是否刚切换；
   - Dex tokenProfile paymentTimestamp、Dex image/header/social 是否刚通过；
   - 新池 pairCreatedAt、首批分钟 K 线是否紧跟社媒/官网/Dex profile 上线。
   结论必须区分: 旧 IP 背景、同日重发射流程、真实叙事驱动、传播/CA 扩散、T0 后放大因素、链/合约不一致反证。

校准样例（用于理解方法，不能机械套用结论）:
- DU / DeFi United Fund 案例中，错误做法是只看 T0±1h，然后说“没有新催化，只是 4/23 老叙事”。
- 正确做法是锁定 2026-04-24 当天，找到 T0 前的 Kelp 当日进展、媒体在 09:17/09:34 PDT 的 DeFi United/KelpDAO recovery 二次扩散，再结合 09:39-09:41 PDT 的连续买盘，结论应是“4/24 当天新增进展 + 媒体二次扩散点火，同名税币 DU 被作为叙事映射标的交易”。
- SPIKE / Spike by Matt Furie 案例中，错误做法是搜到 Matt Furie/Spike 老 IP 或老 Solana 内容后说“只是旧叙事”，另一个错误做法是把官方 `now LIVE on Ethereum`、新社媒入口、新官网合约和 Dex profile 当成叙事本体。正确做法是同时搜 UTC 2026-04-25 和美西 2026-04-24，把旧 IP 背景中可被买盘理解的情绪钩子抽出来，例如 `First Matt Furie Character Created` / `origin of meme culture` / Matt Furie 角色上 ETH；再把官方上线链条标成 `self_launch/baseline_only`，把第三方/KOL 精确 CA 帖标成 `CA_call/distribution`。如果只有官方上线链条、没有第三方可交易扩散，不能给 `ENTER_SMALL`。
- ERC / Expansive Rectal Coin 反例中，错误做法是把 pairCreatedAt、Dex tokenProfile、官方置顶 `now live`、官网 CA 当作“叙事”。这些只是发射流程。正确做法是抽取真实叙事: `ERC-69` meme standard、对 Ethereum ERC 标准的 parody、Truth Terminal / AI 梗源头、0.69% / Vitalik tribute 等情绪点，再用 T0 前第三方精确 CA/KOL 帖证明这套解释被传播到交易人群。

输出 Markdown 结构:
- ALERT: ENTER_SMALL / WATCH / AVOID | 情绪触发点 = ... | 传播路径 = ... | 交易动作 = ...（第一行必须是它，前面不能有标题或寒暄）
- # {row.get('symbol') or '?'} 调查报告
- 交易警报摘要（alert-time 决策、建议仓位、当前复核决策、风险等级、触发条件、失效条件）
- 一句话上涨根因 + 置信度
- 真实叙事驱动 narrative_driver（必须说明市场在买什么概念；若只找到 launch plumbing，必须写“未找到真实叙事驱动”）
- 进场三要素检查（叙事 / 扩散 / 盘口，逐项 pass/fail）
- T0 买/不买理由（最多 5 条）
- 关键价位/MC 与 KOL 快照
- 当日新增叙事扫描表（UTC / 距 T0 / 窗口标签 / 事件 / 证据链接 / 是否可作直接催化，最多 5 行）
- T0 前后 1h 盘口对齐表（UTC / 距 T0 / 事件 / MC或价格变化 / 证据链接 / 证据强度，最多 5 行）
- 24h 背景（只作背景）
- 硬证据 / 社交证据 / Dex 证据 / 放大因素 / 反证
- 最终判断（新闻/名人事件、CTO、Dex paid promo、KOL call、交易所/媒体事件、纯盘口）
- 监控启示（T0 前后应该看什么）
""".strip()


def _subprocess_output_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _report_model_config_args() -> list[str]:
    args = [
        "-c",
        f'model_provider="{DEFAULT_REPORT_MODEL_PROVIDER}"',
        "-c",
        f'model="{DEFAULT_REPORT_MODEL}"',
        "-c",
        f'model_reasoning_effort="{DEFAULT_REPORT_REASONING_EFFORT}"',
        "-c",
        f'model_reasoning_summary="{DEFAULT_REPORT_REASONING_SUMMARY}"',
        "-c",
        "disable_response_storage=true",
        "-c",
        'preferred_auth_method="apikey"',
        "-c",
        'model_providers.crs.name="crs"',
        "-c",
        'model_providers.crs.base_url="http://127.0.0.1:8317/v1"',
        "-c",
        'model_providers.crs.wire_api="responses"',
        "-c",
        "model_providers.crs.requires_openai_auth=false",
        "-c",
        'model_providers.crs.env_key="CRS_OAI_KEY"',
        "-c",
        "features.unified_exec=true",
        "-c",
        "features.shell_snapshot=true",
    ]
    if DEFAULT_REPORT_MODEL_INSTRUCTIONS_FILE and Path(DEFAULT_REPORT_MODEL_INSTRUCTIONS_FILE).is_file():
        args.extend(["-c", f'model_instructions_file="{DEFAULT_REPORT_MODEL_INSTRUCTIONS_FILE}"'])
    if DEFAULT_REPORT_AUTO_COMPACT_TOKEN_LIMIT:
        args.extend(["-c", f"model_auto_compact_token_limit={DEFAULT_REPORT_AUTO_COMPACT_TOKEN_LIMIT}"])
    if DEFAULT_REPORT_CONTEXT_WINDOW:
        args.extend(["-c", f"model_context_window={DEFAULT_REPORT_CONTEXT_WINDOW}"])
    return args


def generate_report_run(row: dict[str, Any], x_ca_prefetch: dict[str, Any] | None = None) -> dict[str, str]:
    token = str(row.get("token_address") or "").lower()
    pair_address = str(row.get("pair_address") or "")
    safe_symbol = re.sub(r"[^A-Za-z0-9_-]+", "", str(row.get("symbol") or "TOKEN"))[:24] or "TOKEN"
    run_id = f"{int(time.time())}-{safe_symbol}-{token[:10]}"
    run_dir = REPORT_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": API_USER_AGENT, "Accept": "application/json"})
    aux_fetch_warnings: list[str] = []
    token_pairs = fetch_json_or_default(
        session,
        DEX_TOKEN_PAIRS_URL.format(token=token),
        default=[],
        warnings=aux_fetch_warnings,
    )
    pair_address = choose_pair_address(row, token_pairs)
    pair_payload = (
        fetch_json_or_default(
            session,
            DEX_PAIR_URL.format(pair=pair_address),
            default={},
            warnings=aux_fetch_warnings,
        )
        if pair_address
        else {}
    )
    orders_payload = fetch_json_or_default(
        session,
        DEX_ORDERS_URL.format(token=token),
        default={},
        warnings=aux_fetch_warnings,
    )
    summary = build_report_summary(row)
    if x_ca_prefetch is None:
        x_ca_prefetch = prefetch_x_ca_evidence(row, summary)
    prompt = build_report_prompt(row, summary, pair_payload, token_pairs, orders_payload, x_ca_prefetch)
    (run_dir / "context.json").write_text(
        json.dumps(
            {
                "row": row,
                "summary": summary,
                "aux_fetch_warnings": aux_fetch_warnings,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (run_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    (run_dir / "dex_pair_current.json").write_text(json.dumps(pair_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "dex_tokens_current.json").write_text(json.dumps(token_pairs, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "dex_orders_current.json").write_text(json.dumps(orders_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "x_ca_search_prefetch.json").write_text(json.dumps(x_ca_prefetch, ensure_ascii=False, indent=2), encoding="utf-8")
    cmd = [
        "codex",
        "exec",
        "--ignore-user-config",
        "--ignore-rules",
        "--dangerously-bypass-approvals-and-sandbox",
        "--skip-git-repo-check",
        "--ephemeral",
        "--cd",
        str(run_dir),
        *_report_model_config_args(),
        "--output-last-message",
        str(run_dir / "last_message.txt"),
        prompt,
    ]
    report_timeout_sec = DEFAULT_REPORT_TIMEOUT_SEC
    (run_dir / "command.json").write_text(
        json.dumps({"cmd": cmd, "timeout_sec": report_timeout_sec}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    env = os.environ.copy()
    codex_home = run_dir / ".codex_home"
    codex_home.mkdir(parents=True, exist_ok=True)
    env["CODEX_HOME"] = str(codex_home)
    env["HOME"] = str(codex_home)
    try:
        proc = subprocess.run(cmd, cwd=run_dir, env=env, capture_output=True, text=True, timeout=report_timeout_sec)
    except subprocess.TimeoutExpired as exc:
        (run_dir / "stdout.log").write_text(_subprocess_output_text(exc.output), encoding="utf-8")
        (run_dir / "stderr.log").write_text(_subprocess_output_text(exc.stderr), encoding="utf-8")
        if isinstance(x_ca_prefetch, dict) and x_ca_prefetch.get("results"):
            markdown = build_prefetch_fallback_report(
                row,
                summary,
                pair_payload,
                x_ca_prefetch,
                reason=f"codex_timeout_{report_timeout_sec}s",
            )
            report_path = run_dir / "report.md"
            report_path.write_text(markdown, encoding="utf-8")
            mirror_dir = REPORT_MIRROR_ROOT / run_id
            mirror_dir.mkdir(parents=True, exist_ok=True)
            mirror_path = mirror_dir / "report.md"
            mirror_path.write_text(markdown, encoding="utf-8")
            agent_fields = parse_agent_alert_decision(markdown)
            return {
                "run_id": run_id,
                "run_dir": str(run_dir),
                "report_path": str(report_path),
                "report_url": f"/reports/{run_id}/report.md",
                "excerpt": compact_report_excerpt(markdown),
                **agent_fields,
            }
        raise RuntimeError(f"report_timeout_{report_timeout_sec}s") from exc
    (run_dir / "stdout.log").write_text(proc.stdout or "", encoding="utf-8")
    (run_dir / "stderr.log").write_text(proc.stderr or "", encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or f"codex exited {proc.returncode}").strip()[:1000])
    markdown = (run_dir / "last_message.txt").read_text(encoding="utf-8", errors="replace").strip()
    if not markdown:
        markdown = (proc.stdout or "").strip()
    if not markdown:
        raise RuntimeError("empty_report")
    report_path = run_dir / "report.md"
    report_path.write_text(markdown, encoding="utf-8")
    mirror_dir = REPORT_MIRROR_ROOT / run_id
    mirror_dir.mkdir(parents=True, exist_ok=True)
    mirror_path = mirror_dir / "report.md"
    mirror_path.write_text(markdown, encoding="utf-8")
    agent_fields = parse_agent_alert_decision(markdown)
    return {
        "run_id": run_id,
        "run_dir": str(run_dir),
        "report_path": str(report_path),
        "report_url": f"/reports/{run_id}/report.md",
        "excerpt": compact_report_excerpt(markdown),
        **agent_fields,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="dexscreen live monitor backend")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18081)
    parser.add_argument("--scan-interval-sec", type=int, default=DEFAULT_SCAN_INTERVAL_SEC)
    parser.add_argument("--report-concurrency", type=int, default=DEFAULT_REPORT_CONCURRENCY)
    parser.add_argument("--adjudication-concurrency", type=int, default=DEFAULT_ADJUDICATION_CONCURRENCY)
    parser.add_argument("--auto-enqueue-limit", type=int, default=DEFAULT_AUTO_ENQUEUE_LIMIT)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    monitor = LiveMonitor(
        config_path=args.config,
        host=args.host,
        port=args.port,
        scan_interval_sec=args.scan_interval_sec,
        report_concurrency=args.report_concurrency,
        adjudication_concurrency=args.adjudication_concurrency,
        auto_enqueue_limit=args.auto_enqueue_limit,
    )
    monitor.start_background()
    LiveHandler.monitor = monitor
    server = ThreadingHTTPServer((args.host, args.port), LiveHandler)
    print(f"[live_monitor] backend http://{args.host}:{args.port}")
    print(f"[live_monitor] frontend assets {OUTPUT_ROOT / INDEX_HTML}")
    server.serve_forever()


if __name__ == "__main__":
    main()
