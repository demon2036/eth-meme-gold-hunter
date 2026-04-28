from __future__ import annotations

import csv
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

from dexscreen.store import DexscreenStore


def load_audit_module():
    path = Path(__file__).resolve().parents[1] / "output" / "update_current_strategy_replay_audit.py"
    spec = importlib.util.spec_from_file_location("update_current_strategy_replay_audit", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _write_strict_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "symbol",
        "token_address",
        "pair_address",
        "debot_url",
        "best_reference_ts",
        "best_reference_utc",
        "best_reference_mc",
        "hit_ts",
        "hit_utc",
        "historical_peak_mc",
        "gain_x",
        "gain_pct",
        "max_holder_count",
        "latest_holder_count",
        "coverage_status",
        "raw_record_count",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_candidates(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def test_build_current_strategy_replay_audit_replays_snapshot_follow_up_and_keeps_late_only_unresolved(
    tmp_path,
) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    strict_csv = tmp_path / "strict.csv"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    pre_token = "0xd4c65c844d17ed43ceaac9a1936527aa43d64852"
    pre_pair = "0x6f9ebf9c0e79c5c037d16200010d2c80b32781cc"
    late_token = "0x934fa222c6d1aa6495658acb156806c3db238a57"
    late_pair = "0x840a491ab9dbaa064494bd012b9272bd9e185e6ff4544eed7b7078285cde16eb"

    source_store = DexscreenStore(source_db)
    source_store.insert_snapshot(
        pool_address=pre_pair,
        ts=1_300,
        token_address=pre_token,
        symbol="ALIENPEPE",
        token_name="Alien Pepe",
        price_usd=0.00001,
        market_cap_usd=75_824.0,
        fdv_usd=75_824.0,
        liquidity_usd=19_254.58,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=-11.79,
        price_change_h1_pct=24.54,
        price_change_h6_pct=6_005.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 126},
    )
    source_store.insert_snapshot(
        pool_address=late_pair,
        ts=1_100,
        token_address=late_token,
        symbol="PEPETIDE",
        token_name="Pepe-132",
        price_usd=0.000247,
        market_cap_usd=247_042.0,
        fdv_usd=247_042.0,
        liquidity_usd=18_764.43,
        volume_m5_usd=179.83,
        volume_h1_usd=464.31,
        price_change_m5_pct=14.48,
        price_change_h1_pct=31.37,
        price_change_h6_pct=65.6,
        tx_buys_m5=1,
        tx_sells_m5=0,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 393},
    )

    _write_strict_csv(
        strict_csv,
        [
            {
                "symbol": "ALIENPEPE",
                "token_address": pre_token,
                "pair_address": pre_pair,
                "debot_url": f"https://app.debot.ai/token/eth/{pre_token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 11_722.0,
                "hit_ts": 1_300,
                "hit_utc": _iso(1_300),
                "historical_peak_mc": 227_211.0,
                "gain_x": 19.383296,
                "gain_pct": 1838.3296,
                "max_holder_count": 158,
                "latest_holder_count": 155,
                "coverage_status": "FN",
                "raw_record_count": 1,
            },
            {
                "symbol": "PEPETIDE",
                "token_address": late_token,
                "pair_address": late_pair,
                "debot_url": f"https://app.debot.ai/token/eth/{late_token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 120_000.0,
                "hit_ts": 1_300,
                "hit_utc": _iso(1_300),
                "historical_peak_mc": 247_042.0,
                "gain_x": 2.058683,
                "gain_pct": 105.8683,
                "max_holder_count": 393,
                "latest_holder_count": 393,
                "coverage_status": "FN",
                "raw_record_count": 1,
            },
        ],
    )

    _write_candidates(
        candidates_path,
        [
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "ALIENPEPE",
                "token_address": pre_token,
                "token_name": "Alien Pepe",
                "pair_address": pre_pair,
                "seen_ts": 1_000,
                "seen_utc": _iso(1_000),
                "price_usd": 0.00001,
                "market_cap_usd": 14_171.0,
                "liquidity_usd": 19_254.58,
                "m5_change_pct": 10.0,
                "h1_change_pct": 10.0,
                "h6_change_pct": 130.0,
                "m5_buys": 1,
                "one_minute_diff_pct": 0.0,
                "holder_count": 56,
                "model_judgment_summary": "PRE_HOLDER_GOLD_WATCH",
                "no_alert_reason": "PRE_HOLDER_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["ignition"],
                    "report_gate_hits": ["dex_ignition"],
                    "report_gate_source": "dex_ignition",
                    "source_rows": {
                        "ignition": {
                            "token": pre_token,
                            "pair": pre_pair,
                            "symbol": "ALIENPEPE",
                            "name": "Alien Pepe",
                            "debot_url": f"https://app.debot.ai/token/eth/{pre_token}",
                            "price_usd": 0.00001,
                            "market_cap_usd": 14_171.0,
                            "liquidity_usd": 19_254.58,
                            "volume_m5_usd": 100.0,
                            "volume_h1_usd": 500.0,
                            "m5_change_pct": 10.0,
                            "h1_change_pct": 10.0,
                            "h6_change_pct": 130.0,
                            "m5_buys": 1,
                            "m5_sells": 1,
                            "holder_count": 56,
                            "report_eligible": True,
                            "report_gate_source": "dex_ignition",
                            "report_gate": {
                                "price_change_m5_gt": 15.0,
                                "txns_m5_buys_min": 2,
                                "market_cap_usd_min": 10_000.0,
                                "liquidity_usd_min": 5_000.0,
                            },
                            "kols": 0,
                            "kol_hold_count": 0,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "PEPETIDE",
                "token_address": late_token,
                "token_name": "Pepe-132",
                "pair_address": late_pair,
                "seen_ts": 1_100,
                "seen_utc": _iso(1_100),
                "price_usd": 0.000247,
                "market_cap_usd": 247_042.0,
                "liquidity_usd": 18_764.43,
                "m5_change_pct": 14.48,
                "h1_change_pct": 31.37,
                "h6_change_pct": 130.0,
                "m5_buys": 1,
                "one_minute_diff_pct": 0.0,
                "holder_count": 393,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank"],
                    "report_gate_hits": ["dex_rank_m5", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": late_token,
                            "pair": late_pair,
                            "symbol": "PEPETIDE",
                            "name": "Pepe-132",
                            "debot_url": f"https://app.debot.ai/token/eth/{late_token}",
                            "price_usd": 0.000247,
                            "market_cap_usd": 247_042.0,
                            "fdv_usd": 247_042.0,
                            "liquidity_usd": 18_764.43,
                            "volume_m5_usd": 179.83,
                            "volume_h1_usd": 464.31,
                            "m5_change_pct": 14.48,
                            "h1_change_pct": 31.37,
                            "h6_change_pct": 130.0,
                            "m5_buys": 1,
                            "m5_sells": 0,
                            "one_minute_diff_pct": 0.0,
                            "holder_count": 393,
                            "board_rank": 15,
                            "timeframe": "m5",
                            "report_gate_source": "dex_rank_m5",
                            "report_gate": {
                                "source": "dex_rank_m5",
                                "rank_by": "m5",
                                "board_rank": 15,
                                "price_change_pct": 14.48,
                            },
                            "report_gate_hits": ["dex_rank_m5"],
                            "kols": 6,
                            "kol_hold_count": 1,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
        ],
    )

    result = audit.build_current_strategy_replay_audit(
        strict_csv_path=strict_csv,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )

    assert result["strict_snapshot_gold_tokens"] == 2
    assert result["current_formal_rescued_tokens"] == 1
    assert result["current_unresolved_tokens"] == 1
    assert result["coverage_by_bucket"]["pre_holder_only"] == {"total": 1, "rescued": 1}
    assert result["coverage_by_bucket"]["late_without_preholder"] == {"total": 1, "rescued": 0}

    rescued_tokens = {(row["symbol"], row["token_address"]) for row in result["rescued"]}
    unresolved_tokens = {(row["symbol"], row["token_address"]) for row in result["unresolved"]}
    assert ("ALIENPEPE", pre_token) in rescued_tokens
    assert ("PEPETIDE", late_token) in unresolved_tokens
    rescued_pre = next(row for row in result["rescued"] if row["token_address"] == pre_token)
    assert rescued_pre["rescue_gate_source"] == "ENTER_100"
    assert rescued_pre["rescue_gate_logic"] == "pre_holder_follow_up_holder_confirmed_still_tradeable"


def test_build_current_strategy_replay_audit_uses_token_history_even_when_strict_pair_differs(tmp_path) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    strict_csv = tmp_path / "strict.csv"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    token = "0x70858e9cc713b353a2e6065dcb886f97015203a5"
    strict_pair = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    live_pair = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    DexscreenStore(source_db).db.close()

    _write_strict_csv(
        strict_csv,
        [
            {
                "symbol": "MEMECOIN",
                "token_address": token,
                "pair_address": strict_pair,
                "debot_url": f"https://app.debot.ai/token/eth/{token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 50_000.0,
                "hit_ts": 1_200,
                "hit_utc": _iso(1_200),
                "historical_peak_mc": 180_000.0,
                "gain_x": 3.6,
                "gain_pct": 260.0,
                "max_holder_count": 160,
                "latest_holder_count": 160,
                "coverage_status": "FN",
                "raw_record_count": 1,
            }
        ],
    )

    _write_candidates(
        candidates_path,
        [
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "MEMECOIN",
                "token_address": token,
                "token_name": "Memecoin",
                "pair_address": live_pair,
                "seen_ts": 1_100,
                "seen_utc": _iso(1_100),
                "price_usd": 0.00008,
                "market_cap_usd": 80_000.0,
                "liquidity_usd": 20_000.0,
                "m5_change_pct": 12.0,
                "h1_change_pct": 140.0,
                "h6_change_pct": 140.0,
                "m5_buys": 9,
                "one_minute_diff_pct": 0.0,
                "holder_count": 160,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank"],
                    "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": token,
                            "pair": live_pair,
                            "symbol": "MEMECOIN",
                            "name": "Memecoin",
                            "debot_url": f"https://app.debot.ai/token/eth/{token}",
                            "price_usd": 0.00008,
                            "market_cap_usd": 80_000.0,
                            "fdv_usd": 80_000.0,
                            "liquidity_usd": 20_000.0,
                            "volume_m5_usd": 500.0,
                            "volume_h1_usd": 2_500.0,
                            "m5_change_pct": 12.0,
                            "h1_change_pct": 140.0,
                            "h6_change_pct": 140.0,
                            "m5_buys": 9,
                            "m5_sells": 1,
                            "one_minute_diff_pct": 0.0,
                            "holder_count": 160,
                            "board_rank": 12,
                            "timeframe": "h1",
                            "report_gate_source": "dex_rank_h1",
                            "report_gate": {
                                "source": "dex_rank_h1",
                                "rank_by": "h1",
                                "board_rank": 12,
                                "price_change_pct": 140.0,
                            },
                            "report_gate_hits": ["dex_rank_h1"],
                            "kols": 2,
                            "kol_hold_count": 1,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            }
        ],
    )

    result = audit.build_current_strategy_replay_audit(
        strict_csv_path=strict_csv,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )

    assert result["current_formal_rescued_tokens"] == 1
    assert result["current_unresolved_tokens"] == 0
    assert result["coverage_by_bucket"]["late_without_preholder"] == {"total": 1, "rescued": 1}


def test_build_current_strategy_replay_audit_rescues_late_forward_audit_with_snapshot_liquidity_when_history_misses_decisive_row(
    tmp_path,
) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    strict_csv = tmp_path / "strict.csv"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    token = "0xa2ed223d3b3cc5d3024803dc4a25681a7f5ea899"
    pair = "0x8a8878048a2bb146826932a2f666c773491a23fd"
    source_store = DexscreenStore(source_db)
    source_store.insert_snapshot(
        pool_address=pair,
        ts=1_150,
        token_address=token,
        symbol="AUDA",
        token_name="Auda",
        price_usd=1.0,
        market_cap_usd=76_870.0,
        fdv_usd=76_870.0,
        liquidity_usd=20_069.98,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=84.69,
        price_change_h1_pct=113.0,
        price_change_h6_pct=71.21,
        tx_buys_m5=11,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={},
    )
    source_store.record_forward_audit(
        action="LATE_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_151,
        market_cap_usd=76_870.0,
        payload={
            "symbol": "AUDA",
            "reason": "holder_gt_100_change_gte_100pct_without_enter_100",
            "source_tags": ["board_rank", "ignition", "movers"],
            "report_gate_hits": ["dex_ignition", "dex_rank_m5", "dex_rank_h1", "LATE_GOLD_WATCH"],
            "one_minute_diff_pct": 0.0,
            "m5_change_pct": 84.69,
            "h1_change_pct": 113.0,
            "h6_change_pct": 71.21,
            "m5_buys": 11,
            "holder_count": 224,
            "enter_100_blockers": [
                "already_reached_100pct_change",
                "market_cap_usd_gt_12000",
                "one_minute_diff_pct_lt_50",
            ],
        },
    )

    _write_strict_csv(
        strict_csv,
        [
            {
                "symbol": "AUDA",
                "token_address": token,
                "pair_address": pair,
                "debot_url": f"https://app.debot.ai/token/eth/{token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 50_870.0,
                "hit_ts": 1_300,
                "hit_utc": _iso(1_300),
                "historical_peak_mc": 144_566.0,
                "gain_x": 2.84,
                "gain_pct": 184.2,
                "max_holder_count": 233,
                "latest_holder_count": 233,
                "coverage_status": "FN",
                "raw_record_count": 1,
            }
        ],
    )

    _write_candidates(
        candidates_path,
        [
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "AUDA",
                "token_address": token,
                "token_name": "Auda",
                "pair_address": pair,
                "seen_ts": 1_220,
                "seen_utc": _iso(1_220),
                "price_usd": 1.0,
                "market_cap_usd": 105_641.0,
                "liquidity_usd": 24_954.63,
                "m5_change_pct": 49.36,
                "h1_change_pct": 193.0,
                "h6_change_pct": 135.0,
                "m5_buys": 9,
                "one_minute_diff_pct": 10.28,
                "holder_count": 226,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank", "ignition"],
                    "report_gate_hits": ["dex_ignition", "dex_rank_h1", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": token,
                            "pair": pair,
                            "symbol": "AUDA",
                            "name": "Auda",
                            "debot_url": f"https://app.debot.ai/token/eth/{token}",
                            "price_usd": 1.0,
                            "market_cap_usd": 105_641.0,
                            "fdv_usd": 105_641.0,
                            "liquidity_usd": 24_954.63,
                            "volume_m5_usd": 500.0,
                            "volume_h1_usd": 2_500.0,
                            "m5_change_pct": 49.36,
                            "h1_change_pct": 193.0,
                            "h6_change_pct": 135.0,
                            "m5_buys": 9,
                            "m5_sells": 1,
                            "one_minute_diff_pct": 10.28,
                            "holder_count": 226,
                            "board_rank": 12,
                            "timeframe": "h1",
                            "report_gate_source": "dex_rank_h1",
                            "report_gate": {
                                "source": "dex_rank_h1",
                                "rank_by": "h1",
                                "board_rank": 12,
                                "price_change_pct": 193.0,
                            },
                            "report_gate_hits": ["dex_rank_h1"],
                            "kols": 0,
                            "kol_hold_count": 0,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            }
        ],
    )

    result = audit.build_current_strategy_replay_audit(
        strict_csv_path=strict_csv,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )

    assert result["current_formal_rescued_tokens"] == 1
    assert result["current_unresolved_tokens"] == 0
    rescued = result["rescued"][0]
    assert rescued["token_address"] == token
    assert rescued["bucket"] == "late_without_preholder"
    assert rescued["rescue_alert_detector"] == "ENTER_100"
    assert rescued["rescue_alert_origin"] == "forward_audit_late_seed"
    assert rescued["rescue_alert_trigger_ts"] == 1_151
    assert rescued["rescue_alert_market_cap_usd"] == 76_870.0
    assert rescued["rescue_gate_source"] == ""
    assert rescued["rescue_gate_logic"] == ""
    assert rescued["rescue_payload"]["liquidity_usd"] == 20_069.98
    assert rescued["rescue_payload"]["report_gate_hits"] == [
        "dex_ignition",
        "dex_rank_m5",
        "dex_rank_h1",
        "LATE_GOLD_WATCH",
    ]


def test_describe_unresolved_late_snapshot_context_reports_before_and_after_first_seen_windows(tmp_path) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    store = DexscreenStore(source_db)
    token = "0x9999999999999999999999999999999999999999"
    pair = "0x1212121212121212121212121212121212121212"

    store.insert_snapshot(
        pool_address=pair,
        ts=900,
        token_address=token,
        symbol="LATE",
        token_name="Late",
        price_usd=1.0,
        market_cap_usd=95_000.0,
        fdv_usd=95_000.0,
        liquidity_usd=18_000.0,
        volume_m5_usd=100.0,
        volume_h1_usd=500.0,
        price_change_m5_pct=22.0,
        price_change_h1_pct=18.0,
        price_change_h6_pct=0.0,
        tx_buys_m5=5,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 88},
    )
    store.insert_snapshot(
        pool_address=pair,
        ts=1_100,
        token_address=token,
        symbol="LATE",
        token_name="Late",
        price_usd=1.0,
        market_cap_usd=99_500.0,
        fdv_usd=99_500.0,
        liquidity_usd=12_000.0,
        volume_m5_usd=100.0,
        volume_h1_usd=500.0,
        price_change_m5_pct=14.0,
        price_change_h1_pct=12.0,
        price_change_h6_pct=0.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={},
    )

    detail = audit.describe_unresolved_late_snapshot_context(
        source_db_path=source_db,
        token_address=token,
        first_seen_ts=1_000,
        hit_ts=1_200,
    )

    assert detail["pre_first_seen_sub100k_snapshot_count"] == 1
    assert detail["best_pre_first_seen_sub100k_market_cap_usd"] == 95_000.0
    assert detail["best_pre_first_seen_sub100k_m5_buys"] == 5
    assert detail["best_pre_first_seen_sub100k_holder_count"] == 88
    assert detail["post_first_seen_sub100k_snapshot_count"] == 1
    assert detail["best_post_first_seen_sub100k_market_cap_usd"] == 99_500.0
    assert detail["best_post_first_seen_sub100k_holder_count"] is None


def test_describe_unresolved_late_snapshot_context_reports_absent_pre100_window(tmp_path) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    store = DexscreenStore(source_db)
    token = "0xabababababababababababababababababababab"
    pair = "0xcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd"

    store.insert_snapshot(
        pool_address=pair,
        ts=1_050,
        token_address=token,
        symbol="LATE",
        token_name="Late",
        price_usd=1.0,
        market_cap_usd=150_000.0,
        fdv_usd=150_000.0,
        liquidity_usd=20_000.0,
        volume_m5_usd=100.0,
        volume_h1_usd=500.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=120.0,
        price_change_h6_pct=0.0,
        tx_buys_m5=9,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 150},
    )

    detail = audit.describe_unresolved_late_snapshot_context(
        source_db_path=source_db,
        token_address=token,
        first_seen_ts=1_000,
        hit_ts=1_200,
    )

    assert detail["pre_first_seen_sub100k_snapshot_count"] == 0
    assert detail["post_first_seen_sub100k_snapshot_count"] == 0
    assert detail["best_pre_first_seen_sub100k_market_cap_usd"] is None
    assert detail["best_post_first_seen_sub100k_market_cap_usd"] is None


def test_annotate_snapshot_achievers_current_strategy_status_updates_source_db(tmp_path) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    strict_csv = tmp_path / "strict.csv"
    candidates_path = tmp_path / "candidates_seen.jsonl"

    rescued_token = "0xd4c65c844d17ed43ceaac9a1936527aa43d64852"
    rescued_pair = "0x6f9ebf9c0e79c5c037d16200010d2c80b32781cc"
    open_token = "0x934fa222c6d1aa6495658acb156806c3db238a57"
    open_pair = "0x840a491ab9dbaa064494bd012b9272bd9e185e6ff4544eed7b7078285cde16eb"

    source_store = DexscreenStore(source_db)
    source_store.insert_snapshot(
        pool_address=rescued_pair,
        ts=1_300,
        token_address=rescued_token,
        symbol="ALIENPEPE",
        token_name="Alien Pepe",
        price_usd=0.00001,
        market_cap_usd=75_824.0,
        fdv_usd=75_824.0,
        liquidity_usd=19_254.58,
        volume_m5_usd=1_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=-11.79,
        price_change_h1_pct=24.54,
        price_change_h6_pct=6_005.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 126},
    )
    source_store.insert_snapshot(
        pool_address=open_pair,
        ts=1_100,
        token_address=open_token,
        symbol="PEPETIDE",
        token_name="Pepe-132",
        price_usd=0.000247,
        market_cap_usd=247_042.0,
        fdv_usd=247_042.0,
        liquidity_usd=18_764.43,
        volume_m5_usd=179.83,
        volume_h1_usd=464.31,
        price_change_m5_pct=14.48,
        price_change_h1_pct=31.37,
        price_change_h6_pct=65.6,
        tx_buys_m5=1,
        tx_sells_m5=0,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 393},
    )
    source_store.db.execute(
        "CREATE TABLE IF NOT EXISTS achievers_seen ("
        "achiever_id TEXT PRIMARY KEY, token_address TEXT, pair_address TEXT, symbol TEXT, "
        "reference_ts INTEGER NOT NULL, reference_mc REAL, hit_ts INTEGER, hit_path TEXT NOT NULL, "
        "peak_mc_1h REAL, peak_mc_6h REAL, covered_by_alert_id TEXT, coverage_status TEXT NOT NULL, "
        "data_gap TEXT, source TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}', "
        "current_strategy_status TEXT NOT NULL DEFAULT 'raw_only', actionable INTEGER NOT NULL DEFAULT 1, root_cause TEXT NOT NULL DEFAULT ''"
        ")"
    )
    for token, pair, symbol, reference_mc, peak in (
        (rescued_token, rescued_pair, "ALIENPEPE", 11_722.0, 227_211.0),
        (open_token, open_pair, "PEPETIDE", 120_000.0, 247_042.0),
    ):
        payload = {
            "achiever_id": f"1h_2x:{pair}:1000",
            "token_address": token,
            "pair_address": pair,
            "symbol": symbol,
            "reference_ts": 1_000,
            "reference_mc": reference_mc,
            "hit_ts": 1_300,
            "hit_path": "1h_2x",
            "peak_mc_1h": peak,
            "peak_mc_6h": peak,
            "covered_by_alert_id": "",
            "coverage_status": "FN",
            "data_gap": "",
            "source": "snapshot_scan",
            "strategy_version": "test_strategy",
        }
        source_store.db.execute(
            "INSERT INTO achievers_seen("
            "achiever_id, token_address, pair_address, symbol, reference_ts, reference_mc, hit_ts, hit_path, "
            "peak_mc_1h, peak_mc_6h, covered_by_alert_id, coverage_status, data_gap, source, strategy_version, raw_json, "
            "current_strategy_status, actionable, root_cause"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                payload["achiever_id"],
                token,
                pair,
                symbol,
                1_000,
                reference_mc,
                1_300,
                "1h_2x",
                peak,
                peak,
                "",
                "FN",
                "",
                "snapshot_scan",
                "test_strategy",
                json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "raw_only",
                1,
                "",
            ),
        )
    source_store.db.commit()

    _write_strict_csv(
        strict_csv,
        [
            {
                "symbol": "ALIENPEPE",
                "token_address": rescued_token,
                "pair_address": rescued_pair,
                "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 11_722.0,
                "hit_ts": 1_300,
                "hit_utc": _iso(1_300),
                "historical_peak_mc": 227_211.0,
                "gain_x": 19.383296,
                "gain_pct": 1838.3296,
                "max_holder_count": 158,
                "latest_holder_count": 155,
                "coverage_status": "FN",
                "raw_record_count": 1,
            },
            {
                "symbol": "PEPETIDE",
                "token_address": open_token,
                "pair_address": open_pair,
                "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
                "best_reference_ts": 1_000,
                "best_reference_utc": _iso(1_000),
                "best_reference_mc": 120_000.0,
                "hit_ts": 1_300,
                "hit_utc": _iso(1_300),
                "historical_peak_mc": 247_042.0,
                "gain_x": 2.058683,
                "gain_pct": 105.8683,
                "max_holder_count": 393,
                "latest_holder_count": 393,
                "coverage_status": "FN",
                "raw_record_count": 1,
            },
        ],
    )
    _write_candidates(
        candidates_path,
        [
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "ALIENPEPE",
                "token_address": rescued_token,
                "token_name": "Alien Pepe",
                "pair_address": rescued_pair,
                "seen_ts": 1_000,
                "seen_utc": _iso(1_000),
                "price_usd": 0.00001,
                "market_cap_usd": 14_171.0,
                "liquidity_usd": 19_254.58,
                "m5_change_pct": 10.0,
                "h1_change_pct": 10.0,
                "h6_change_pct": 130.0,
                "m5_buys": 1,
                "one_minute_diff_pct": 0.0,
                "holder_count": 56,
                "model_judgment_summary": "PRE_HOLDER_GOLD_WATCH",
                "no_alert_reason": "PRE_HOLDER_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["ignition"],
                    "report_gate_hits": ["dex_ignition"],
                    "report_gate_source": "dex_ignition",
                    "source_rows": {
                        "ignition": {
                            "token": rescued_token,
                            "pair": rescued_pair,
                            "symbol": "ALIENPEPE",
                            "name": "Alien Pepe",
                            "debot_url": f"https://app.debot.ai/token/eth/{rescued_token}",
                            "price_usd": 0.00001,
                            "market_cap_usd": 14_171.0,
                            "liquidity_usd": 19_254.58,
                            "volume_m5_usd": 100.0,
                            "volume_h1_usd": 500.0,
                            "m5_change_pct": 10.0,
                            "h1_change_pct": 10.0,
                            "h6_change_pct": 130.0,
                            "m5_buys": 1,
                            "m5_sells": 1,
                            "holder_count": 56,
                            "report_eligible": True,
                            "report_gate_source": "dex_ignition",
                            "report_gate": {
                                "price_change_m5_gt": 15.0,
                                "txns_m5_buys_min": 2,
                                "market_cap_usd_min": 10_000.0,
                                "liquidity_usd_min": 5_000.0,
                            },
                            "kols": 0,
                            "kol_hold_count": 0,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
            {
                "chain": "ethereum",
                "decision": "WATCH",
                "symbol": "PEPETIDE",
                "token_address": open_token,
                "token_name": "Pepe-132",
                "pair_address": open_pair,
                "seen_ts": 1_100,
                "seen_utc": _iso(1_100),
                "price_usd": 0.000247,
                "market_cap_usd": 247_042.0,
                "liquidity_usd": 18_764.43,
                "m5_change_pct": 14.48,
                "h1_change_pct": 31.37,
                "h6_change_pct": 130.0,
                "m5_buys": 1,
                "one_minute_diff_pct": 0.0,
                "holder_count": 393,
                "model_judgment_summary": "LATE_GOLD_WATCH",
                "no_alert_reason": "LATE_GOLD_WATCH",
                "raw_context_snapshot": {
                    "source_tags": ["board_rank"],
                    "report_gate_hits": ["dex_rank_m5", "LATE_GOLD_WATCH"],
                    "report_gate_source": "LATE_GOLD_WATCH",
                    "source_rows": {
                        "board_rank": {
                            "token": open_token,
                            "pair": open_pair,
                            "symbol": "PEPETIDE",
                            "name": "Pepe-132",
                            "debot_url": f"https://app.debot.ai/token/eth/{open_token}",
                            "price_usd": 0.000247,
                            "market_cap_usd": 247_042.0,
                            "fdv_usd": 247_042.0,
                            "liquidity_usd": 18_764.43,
                            "volume_m5_usd": 179.83,
                            "volume_h1_usd": 464.31,
                            "m5_change_pct": 14.48,
                            "h1_change_pct": 31.37,
                            "h6_change_pct": 130.0,
                            "m5_buys": 1,
                            "m5_sells": 0,
                            "one_minute_diff_pct": 0.0,
                            "holder_count": 393,
                            "board_rank": 15,
                            "timeframe": "m5",
                            "report_gate_source": "dex_rank_m5",
                            "report_gate": {
                                "source": "dex_rank_m5",
                                "rank_by": "m5",
                                "board_rank": 15,
                                "price_change_pct": 14.48,
                            },
                            "report_gate_hits": ["dex_rank_m5"],
                            "kols": 6,
                            "kol_hold_count": 1,
                            "smart_wallet_count": 0,
                        }
                    },
                },
            },
        ],
    )

    result = audit.build_current_strategy_replay_audit(
        strict_csv_path=strict_csv,
        candidates_path=candidates_path,
        source_db_path=source_db,
    )
    annotation = audit.annotate_snapshot_achievers_current_strategy_status(
        source_db_path=source_db,
        audit=result,
    )

    assert annotation["ok"] is True
    assert annotation["updated_rows"] == 2
    rows = source_store.db.execute(
        "SELECT token_address, current_strategy_status, actionable, root_cause "
        "FROM achievers_seen WHERE source='snapshot_scan' ORDER BY token_address ASC"
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        (open_token, "still_open", 1, "strict_snapshot_late_without_preholder_not_rescued"),
        (rescued_token, "rescued", 0, "current_strategy_rescued"),
    ]


def test_annotate_snapshot_achievers_current_strategy_status_marks_pre_holder_only_unactionable(tmp_path) -> None:
    audit = load_audit_module()
    source_db = tmp_path / "source.db"
    store = DexscreenStore(source_db)
    token = "0xc74f28e0b71743d43af329b5e0259fcfda91ba6e"
    pair = "0x0ff11d766a6fdf24348a513ae664868282923589"
    store.db.execute(
        "CREATE TABLE IF NOT EXISTS achievers_seen ("
        "achiever_id TEXT PRIMARY KEY, token_address TEXT, pair_address TEXT, symbol TEXT, "
        "reference_ts INTEGER NOT NULL, reference_mc REAL, hit_ts INTEGER, hit_path TEXT NOT NULL, "
        "peak_mc_1h REAL, peak_mc_6h REAL, covered_by_alert_id TEXT, coverage_status TEXT NOT NULL, "
        "data_gap TEXT, source TEXT, strategy_version TEXT NOT NULL, raw_json TEXT NOT NULL DEFAULT '{}', "
        "current_strategy_status TEXT NOT NULL DEFAULT 'raw_only', actionable INTEGER NOT NULL DEFAULT 1, root_cause TEXT NOT NULL DEFAULT ''"
        ")"
    )
    payload = {
        "achiever_id": f"1h_2x:{pair}:1000",
        "token_address": token,
        "pair_address": pair,
        "symbol": "HENRY",
        "reference_ts": 1_000,
        "reference_mc": 19_851.0,
        "hit_ts": 1_300,
        "hit_path": "1h_2x",
        "peak_mc_1h": 217_724.0,
        "peak_mc_6h": 1_508_537.0,
        "coverage_status": "FN",
        "source": "snapshot_scan",
        "strategy_version": "test_strategy",
    }
    store.db.execute(
        "INSERT INTO achievers_seen("
        "achiever_id, token_address, pair_address, symbol, reference_ts, reference_mc, hit_ts, hit_path, "
        "peak_mc_1h, peak_mc_6h, covered_by_alert_id, coverage_status, data_gap, source, strategy_version, raw_json, "
        "current_strategy_status, actionable, root_cause"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            payload["achiever_id"],
            token,
            pair,
            "HENRY",
            1_000,
            19_851.0,
            1_300,
            "1h_2x",
            217_724.0,
            1_508_537.0,
            "",
            "FN",
            "",
            "snapshot_scan",
            "test_strategy",
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            "raw_only",
            1,
            "",
        ),
    )
    store.db.commit()

    annotation = audit.annotate_snapshot_achievers_current_strategy_status(
        source_db_path=source_db,
        audit={
            "entries": [
                {
                    "token_address": token,
                    "pair_address": pair,
                    "best_reference_ts": 1_000,
                    "bucket": "pre_holder_only",
                    "rescued": False,
                }
            ]
        },
    )

    assert annotation["ok"] is True
    row = store.db.execute(
        "SELECT current_strategy_status, actionable, root_cause FROM achievers_seen WHERE token_address=?",
        (token,),
    ).fetchone()
    assert tuple(row) == ("still_open", 0, "strict_snapshot_pre_holder_only_not_rescued")
