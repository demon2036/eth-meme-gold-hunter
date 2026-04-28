from __future__ import annotations

import importlib.util
from pathlib import Path

from dexscreen.store import DexscreenStore


def load_module():
    path = Path(__file__).resolve().parents[1] / "output" / "bootstrap_preholder_context.py"
    spec = importlib.util.spec_from_file_location("bootstrap_preholder_context", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_bootstrap_preholder_context_copies_recent_preholder_seeds_and_snapshots_without_formal_alerts(
    tmp_path,
) -> None:
    module = load_module()
    source_db = tmp_path / "source.db"
    target_db = tmp_path / "target.db"

    source = DexscreenStore(source_db)
    target = DexscreenStore(target_db)

    pair = "0xpair-pre"
    token = "0xtoken-pre"
    other_pair = "0xpair-other"
    other_token = "0xtoken-other"

    source.record_forward_audit(
        action="PRE_HOLDER_GOLD_WATCH",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_000,
        market_cap_usd=12_000.0,
        payload={"symbol": "PRE", "holder_count": 78},
    )
    source.record_forward_audit(
        action="SOURCE_BLIND_GOLD_WATCH",
        pool_address=other_pair,
        token_address=other_token,
        trigger_ts=1_100,
        market_cap_usd=9_000.0,
        payload={"symbol": "OTHER", "holder_count": 55},
    )
    source.record_alert(
        detector="ENTER_100",
        pool_address=pair,
        token_address=token,
        trigger_ts=1_200,
        market_cap_usd=30_000.0,
        payload={"symbol": "PRE"},
    )
    source.insert_snapshot(
        pool_address=pair,
        ts=1_000,
        token_address=token,
        symbol="PRE",
        token_name="Pre Holder",
        price_usd=0.00001,
        market_cap_usd=12_000.0,
        fdv_usd=12_000.0,
        liquidity_usd=6_000.0,
        volume_m5_usd=100.0,
        volume_h1_usd=400.0,
        price_change_m5_pct=5.0,
        price_change_h1_pct=80.0,
        price_change_h6_pct=150.0,
        tx_buys_m5=2,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 78},
    )
    source.insert_snapshot(
        pool_address=pair,
        ts=1_250,
        token_address=token,
        symbol="PRE",
        token_name="Pre Holder",
        price_usd=0.00002,
        market_cap_usd=24_000.0,
        fdv_usd=24_000.0,
        liquidity_usd=7_000.0,
        volume_m5_usd=150.0,
        volume_h1_usd=500.0,
        price_change_m5_pct=10.0,
        price_change_h1_pct=120.0,
        price_change_h6_pct=220.0,
        tx_buys_m5=4,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 104},
    )
    source.insert_snapshot(
        pool_address=other_pair,
        ts=1_260,
        token_address=other_token,
        symbol="OTHER",
        token_name="Other",
        price_usd=0.00003,
        market_cap_usd=18_000.0,
        fdv_usd=18_000.0,
        liquidity_usd=5_000.0,
        volume_m5_usd=90.0,
        volume_h1_usd=300.0,
        price_change_m5_pct=7.0,
        price_change_h1_pct=40.0,
        price_change_h6_pct=90.0,
        tx_buys_m5=1,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"holder_count": 50},
    )

    summary = module.bootstrap_preholder_context(
        source_db_path=source_db,
        target_db_path=target_db,
        current_ts=1_300,
        lookback_sec=600,
    )

    assert summary["copied_forward_audits"] == 1
    assert summary["copied_snapshots"] == 2
    assert summary["copied_alerts"] == 0

    copied_seed = target.get_earliest_forward_audit(pool_address=pair, action="PRE_HOLDER_GOLD_WATCH")
    assert copied_seed is not None
    assert copied_seed["token_address"] == token
    assert target.get_earliest_forward_audit(pool_address=other_pair, action="SOURCE_BLIND_GOLD_WATCH") is None

    target_snapshot_count = target.db.execute(
        "SELECT COUNT(*) FROM snapshots WHERE pool_address=?",
        (pair,),
    ).fetchone()[0]
    other_snapshot_count = target.db.execute(
        "SELECT COUNT(*) FROM snapshots WHERE pool_address=?",
        (other_pair,),
    ).fetchone()[0]
    target_enter_count = target.db.execute(
        "SELECT COUNT(*) FROM alerts WHERE detector='ENTER_100'"
    ).fetchone()[0]

    assert target_snapshot_count == 2
    assert other_snapshot_count == 0
    assert target_enter_count == 0
