from __future__ import annotations

import json

from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def _insert_snapshot_gold_achiever(
    store: DexscreenStore,
    *,
    achiever_id: str,
    token: str,
    pair: str,
    symbol: str,
    reference_ts: int,
    reference_mc: float,
    hit_ts: int,
    peak_mc_1h: float,
    peak_mc_6h: float,
    coverage_status: str = "FN",
    current_strategy_status: str = "raw_only",
    actionable: int = 1,
    root_cause: str = "",
) -> None:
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
        "achiever_id": achiever_id,
        "token_address": token,
        "pair_address": pair,
        "symbol": symbol,
        "reference_ts": reference_ts,
        "reference_mc": reference_mc,
        "hit_ts": hit_ts,
        "hit_path": "1h_2x",
        "peak_mc_1h": peak_mc_1h,
        "peak_mc_6h": peak_mc_6h,
        "covered_by_alert_id": "",
        "coverage_status": coverage_status,
        "data_gap": "",
        "source": "snapshot_scan",
        "strategy_version": "test_strategy",
        "current_strategy_status": current_strategy_status,
        "actionable": bool(actionable),
        "root_cause": root_cause,
    }
    store.db.execute(
        "INSERT INTO achievers_seen("
        "achiever_id, token_address, pair_address, symbol, reference_ts, reference_mc, hit_ts, hit_path, "
        "peak_mc_1h, peak_mc_6h, covered_by_alert_id, coverage_status, data_gap, source, strategy_version, raw_json, "
        "current_strategy_status, actionable, root_cause"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            achiever_id,
            token.lower(),
            pair.lower(),
            symbol,
            reference_ts,
            reference_mc,
            hit_ts,
            "1h_2x",
            peak_mc_1h,
            peak_mc_6h,
            "",
            coverage_status,
            "",
            "snapshot_scan",
            "test_strategy",
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            current_strategy_status,
            int(actionable),
            root_cause,
        ),
    )
    store.db.commit()


def test_snapshot_gold_follow_up_promotes_still_tradeable_snapshot_fn(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xd9d0a844c8d836525587e7d010a43ec846dd1110"
    pair = "0x52e848fd6037c2c1e07789304271d0c1bdc4110ad8fc58c701e0028db5f7be9d"
    _insert_snapshot_gold_achiever(
        store,
        achiever_id=f"1h_2x:{pair}:1000",
        token=token,
        pair=pair,
        symbol="Othismos",
        reference_ts=1_000,
        reference_mc=68_614.0,
        hit_ts=1_120,
        peak_mc_1h=221_426.0,
        peak_mc_6h=221_426.0,
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "Othismos",
                "name": "Othismos",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 91_225.0,
                "liquidity_usd": 28_953.11,
                "m5_change_pct": 6.95,
                "h1_change_pct": 5.6,
                "h6_change_pct": 212.0,
                "m5_buys": 4,
                "holder_count": 368,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    alert = store.get_latest_alert(pool_address=pair)
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert "SNAPSHOT_GOLD_FOLLOW_UP" in row["report_gate_hits"]
    assert row["snapshot_gold_follow_up_reason"] == "snapshot_gold_uncovered_still_tradeable_continuation"
    assert alert is not None
    assert alert["detector"] == "ENTER_100"
    assert alert["market_cap_usd"] == 91_225.0
    assert alert["payload"]["snapshot_gold_reference_ts"] == 1_000
    assert alert["payload"]["snapshot_gold_reference_mc"] == 68_614.0


def test_snapshot_gold_follow_up_does_not_promote_weak_continuation_snapshot_fn(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xee7cc0d7c0e7b092ad18bee6c1db2a122dc5343d"
    pair = "0x0205a843d9d57e5d7f6f0586d3c30d2dfcf0af74"
    _insert_snapshot_gold_achiever(
        store,
        achiever_id=f"1h_2x:{pair}:1000",
        token=token,
        pair=pair,
        symbol="NICE",
        reference_ts=1_000,
        reference_mc=80_568.0,
        hit_ts=1_120,
        peak_mc_1h=397_038.0,
        peak_mc_6h=397_038.0,
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "NICE",
                "name": "NICE",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 171_264.0,
                "liquidity_usd": 43_791.62,
                "m5_change_pct": 3.93,
                "h1_change_pct": -3.76,
                "h6_change_pct": -9.49,
                "m5_buys": 4,
                "holder_count": 555,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert "SNAPSHOT_GOLD_FOLLOW_UP" not in (row.get("report_gate_hits") or [])
    assert store.get_latest_alert(pool_address=pair) is None


def test_snapshot_gold_follow_up_skips_rescued_snapshot_achiever(tmp_path) -> None:
    store = DexscreenStore(tmp_path / "dexscreen.db")
    token = "0xd9d0a844c8d836525587e7d010a43ec846dd1110"
    pair = "0x52e848fd6037c2c1e07789304271d0c1bdc4110ad8fc58c701e0028db5f7be9d"
    _insert_snapshot_gold_achiever(
        store,
        achiever_id=f"1h_2x:{pair}:1000",
        token=token,
        pair=pair,
        symbol="Othismos",
        reference_ts=1_000,
        reference_mc=68_614.0,
        hit_ts=1_120,
        peak_mc_1h=221_426.0,
        peak_mc_6h=221_426.0,
        current_strategy_status="rescued",
        actionable=0,
        root_cause="current_strategy_rescued",
    )

    [row] = enrich_board_with_alert_outcomes(
        [
            {
                "token_address": token,
                "pair_address": pair,
                "pair": pair,
                "symbol": "Othismos",
                "name": "Othismos",
                "source_tags": ["board_rank"],
                "report_gate_hits": ["dex_rank_h6", "LATE_GOLD_WATCH"],
                "report_gate_source": "LATE_GOLD_WATCH",
                "alert_action": "LATE_GOLD_WATCH",
                "report_eligible": True,
                "alert_eligible": True,
                "market_cap_usd": 91_225.0,
                "liquidity_usd": 28_953.11,
                "m5_change_pct": 6.95,
                "h1_change_pct": 5.6,
                "h6_change_pct": 212.0,
                "m5_buys": 4,
                "holder_count": 368,
            }
        ],
        store=store,
        current_ts=1_300,
    )

    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert "SNAPSHOT_GOLD_FOLLOW_UP" not in (row.get("report_gate_hits") or [])
    assert store.get_latest_alert(pool_address=pair) is None
