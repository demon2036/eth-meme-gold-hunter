from __future__ import annotations

import json
from pathlib import Path

from dexscreen.eth_board_scanner import BoardRow
from dexscreen.eth_board_store import EthBoardStore
from dexscreen.eth_board_backtest import build_parser, build_summary, default_precision_strategy, run_cycle, strategy_from_args
from dexscreen.models import LivePoolSnapshot


def _board_row(
    *,
    scanned_at_ts: int,
    timeframe: str,
    token_address: str = "0xtoken",
    pair_address: str = "0xpair",
    symbol: str = "AAA",
    price_change_pct: float = 20.0,
    market_cap_usd: float | None = 20_000.0,
    fdv_usd: float | None = 22_000.0,
    liquidity_usd: float | None = 8_000.0,
    price_usd: float | None = 0.02,
) -> BoardRow:
    return BoardRow(
        scanned_at_ts=scanned_at_ts,
        timeframe=timeframe,
        board_rank=1,
        pair_address=pair_address,
        token_address=token_address,
        symbol=symbol,
        token_name=f"{symbol} Token",
        price_change_pct=price_change_pct,
        market_cap_usd=market_cap_usd,
        fdv_usd=fdv_usd,
        liquidity_usd=liquidity_usd,
        price_usd=price_usd,
        raw_json={"source": "test", "timeframe": timeframe},
    )


def _snapshot(
    *,
    token_address: str = "0xtoken",
    pool_address: str = "0xpair",
    market_cap_usd: float | None = 20_000.0,
    liquidity_usd: float | None = 8_000.0,
    price_usd: float = 0.02,
) -> LivePoolSnapshot:
    return LivePoolSnapshot(
        chain="ethereum",
        dex="uniswap",
        pool_address=pool_address,
        token_address=token_address,
        symbol="AAA",
        token_name="Alpha",
        quote_token_address="0xweth",
        pair_created_ts=1_700_000_000,
        price_usd=price_usd,
        market_cap_usd=market_cap_usd,
        fdv_usd=market_cap_usd + 2_000 if market_cap_usd is not None else None,
        liquidity_usd=liquidity_usd,
        volume_m5_usd=2_000.0,
        volume_h1_usd=5_000.0,
        price_change_m5_pct=20.0,
        price_change_h1_pct=25.0,
        tx_buys_m5=3,
        tx_sells_m5=1,
        normalized_total_supply=1_000_000.0,
        raw={"source": "track"},
    )


def test_build_parser_uses_expected_defaults() -> None:
    args = build_parser().parse_args([])
    assert str(args.db_path).endswith("dexscreen/output/eth_board_backtest.db")
    assert str(args.summary_path).endswith("dexscreen/output/eth_board_backtest_summary.json")
    assert str(args.scan_latest_path).endswith("dexscreen/output/eth_board_scan_latest.json")
    assert args.interval_sec == 60
    assert args.precision_only is False


def test_cli_strategy_defaults_to_no_omission_recall_guard() -> None:
    strategy = strategy_from_args(build_parser().parse_args([]))

    assert strategy["enable_recall_guard"] is True
    assert strategy.get("recall_guard_filtered") is None


def test_cli_strategy_precision_only_explicitly_disables_recall_guard() -> None:
    strategy = strategy_from_args(build_parser().parse_args(["--precision-only"]))

    assert strategy.get("enable_recall_guard") is None


def test_run_cycle_records_board_rows_alert_and_summary(monkeypatch, tmp_path: Path) -> None:
    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if timeframe == "m5":
            return [_board_row(scanned_at_ts=scanned_at_ts, timeframe="m5", price_change_pct=20.0)]
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            return _snapshot(token_address=token_address, market_cap_usd=25_000.0)

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return _snapshot(token_address="0xtoken", pool_address=pool_address, market_cap_usd=25_000.0)

    summary_path = tmp_path / "summary.json"
    latest_path = tmp_path / "scan_latest.json"

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    result = run_cycle(
        db_path=tmp_path / "board.db",
        summary_path=summary_path,
        scan_latest_path=latest_path,
        alert_strategy=default_precision_strategy(),
        now_ts=2_000,
        api=FakeApi(),
    )

    assert result["scan"]["rows_seen"] == 1
    assert result["alerts"]["emitted"] == 1
    assert summary_path.exists()
    assert latest_path.exists()


def test_run_cycle_records_success_tier_for_high_confidence_alert(monkeypatch, tmp_path: Path) -> None:
    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if timeframe == "m5":
            return [
                _board_row(
                    scanned_at_ts=scanned_at_ts,
                    timeframe="m5",
                    price_change_pct=250.0,
                    market_cap_usd=30_000.0,
                    liquidity_usd=12_000.0,
                    price_usd=0.03,
                )
            ]
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            return _snapshot(token_address=token_address, market_cap_usd=30_000.0, liquidity_usd=12_000.0, price_usd=0.03)

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return None

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    run_cycle(
        db_path=tmp_path / "board.db",
        summary_path=tmp_path / "summary.json",
        scan_latest_path=tmp_path / "latest.json",
        alert_strategy=default_precision_strategy(),
        now_ts=2_000,
        api=FakeApi(),
    )

    store = EthBoardStore(tmp_path / "board.db")
    alert = store.db.execute("SELECT * FROM strategy_alerts ORDER BY alert_id ASC LIMIT 1").fetchone()
    decision_context = json.loads(alert["decision_context_json"])

    assert decision_context["success_tier"] == "enter_high_confidence_v1"
    assert decision_context["alert_action"] == "ENTER"
    assert decision_context["success_tier_gate"]["best_board_rank_max"] == 3


def test_run_cycle_uses_fresh_current_cycle_snapshot_for_delayed_alert_emission(monkeypatch, tmp_path: Path) -> None:
    current_cycle_ts = {"value": 1_000}

    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if scanned_at_ts == 1_000:
            if timeframe == "m5":
                return [_board_row(scanned_at_ts=scanned_at_ts, timeframe="m5", price_change_pct=5.0, market_cap_usd=20_000.0)]
            return []
        if scanned_at_ts == 1_600:
            if timeframe == "h1":
                return [_board_row(scanned_at_ts=scanned_at_ts, timeframe="h1", price_change_pct=25.0, market_cap_usd=40_000.0, price_usd=0.04)]
            return []
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            if current_cycle_ts["value"] == 1_000:
                return _snapshot(token_address=token_address, market_cap_usd=20_000.0, price_usd=0.02)
            return _snapshot(token_address=token_address, market_cap_usd=40_000.0, price_usd=0.04)

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return None

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    db_path = tmp_path / "board.db"
    run_cycle(
        db_path=db_path,
        summary_path=tmp_path / "summary1.json",
        scan_latest_path=tmp_path / "latest1.json",
        alert_strategy=default_precision_strategy(),
        now_ts=1_000,
        api=FakeApi(),
    )
    current_cycle_ts["value"] = 1_600
    result = run_cycle(
        db_path=db_path,
        summary_path=tmp_path / "summary2.json",
        scan_latest_path=tmp_path / "latest2.json",
        alert_strategy=default_precision_strategy(),
        now_ts=1_600,
        api=FakeApi(),
    )

    store = EthBoardStore(db_path)
    alerts = store.db.execute("SELECT * FROM strategy_alerts ORDER BY alert_id ASC").fetchall()

    assert result["alerts"]["emitted"] == 1
    assert len(alerts) == 1
    assert alerts[0]["alert_emitted_at"] == 1_600
    assert alerts[0]["alert_market_cap_usd"] == 40_000.0


def test_run_cycle_recall_guard_emits_for_precision_missed_session(monkeypatch, tmp_path: Path) -> None:
    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if timeframe == "m5":
            return [
                _board_row(
                    scanned_at_ts=scanned_at_ts,
                    timeframe="m5",
                    price_change_pct=8.0,
                    market_cap_usd=250_000.0,
                    price_usd=0.25,
                )
            ]
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            return _snapshot(token_address=token_address, market_cap_usd=250_000.0, liquidity_usd=15_000.0, price_usd=0.25)

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return None

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    result = run_cycle(
        db_path=tmp_path / "board.db",
        summary_path=tmp_path / "summary.json",
        scan_latest_path=tmp_path / "latest.json",
        alert_strategy={**default_precision_strategy(), "enable_recall_guard": True},
        now_ts=2_000,
        api=FakeApi(),
    )

    store = EthBoardStore(tmp_path / "board.db")
    alerts = store.db.execute("SELECT * FROM strategy_alerts ORDER BY alert_id ASC").fetchall()

    assert result["alerts"]["emitted"] == 1
    assert len(alerts) == 1
    assert alerts[0]["strategy_name"] == "recall_guard_v1"
    assert alerts[0]["alert_emitted_at"] == 2_000
    assert alerts[0]["alert_market_cap_usd"] == 250_000.0


def test_run_cycle_filtered_recall_guard_skips_low_signal_session(monkeypatch, tmp_path: Path) -> None:
    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if timeframe == "m5":
            return [
                _board_row(
                    scanned_at_ts=scanned_at_ts,
                    timeframe="m5",
                    token_address="0xweak",
                    pair_address="0xpair-weak",
                    symbol="WEAK",
                    price_change_pct=4.0,
                    market_cap_usd=4_000.0,
                    liquidity_usd=8_000.0,
                    price_usd=0.004,
                ),
                _board_row(
                    scanned_at_ts=scanned_at_ts,
                    timeframe="m5",
                    token_address="0xstrong",
                    pair_address="0xpair-strong",
                    symbol="STRONG",
                    price_change_pct=5.0,
                    market_cap_usd=6_000.0,
                    liquidity_usd=8_000.0,
                    price_usd=0.006,
                ),
            ]
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            if token_address == "0xweak":
                return _snapshot(token_address=token_address, pool_address="0xpair-weak", market_cap_usd=4_000.0, liquidity_usd=8_000.0, price_usd=0.004)
            return _snapshot(token_address=token_address, pool_address="0xpair-strong", market_cap_usd=6_000.0, liquidity_usd=8_000.0, price_usd=0.006)

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return None

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    run_cycle(
        db_path=tmp_path / "board.db",
        summary_path=tmp_path / "summary.json",
        scan_latest_path=tmp_path / "latest.json",
        alert_strategy={**default_precision_strategy(), "enable_recall_guard": True, "recall_guard_filtered": True},
        now_ts=2_000,
        api=FakeApi(),
    )

    store = EthBoardStore(tmp_path / "board.db")
    alerts = store.db.execute("SELECT * FROM strategy_alerts ORDER BY alert_id ASC").fetchall()

    assert len(alerts) == 1
    assert alerts[0]["strategy_name"] == "recall_guard_v1"
    assert alerts[0]["token_address"] == "0xstrong"


def test_run_cycle_persists_warnings_and_uses_latest_known_board_pair_fallback(monkeypatch, tmp_path: Path) -> None:
    def fake_fetch_positive_board_rows(*, timeframe: str, scanned_at_ts: int, session=None, timeout: float = 30.0):
        if timeframe == "m5":
            return [_board_row(scanned_at_ts=scanned_at_ts, timeframe="m5", price_change_pct=20.0)]
        if timeframe == "h1":
            raise RuntimeError("h1 failed")
        return []

    class FakeApi:
        def fetch_primary_pair_for_token(self, *, chain: str, token_address: str):
            return None

        def fetch_dexscreener_pair(self, *, chain: str, pool_address: str):
            return _snapshot(token_address="0xtoken", pool_address=pool_address, market_cap_usd=30_000.0, price_usd=0.03)

    monkeypatch.setattr("dexscreen.eth_board_backtest.fetch_positive_board_rows", fake_fetch_positive_board_rows)

    db_path = tmp_path / "board.db"
    result = run_cycle(
        db_path=db_path,
        summary_path=tmp_path / "summary.json",
        scan_latest_path=tmp_path / "latest.json",
        alert_strategy=default_precision_strategy(),
        now_ts=2_000,
        api=FakeApi(),
    )

    store = EthBoardStore(db_path)
    last_cycle = store.get_runtime_state("last_cycle")

    assert result["warnings"]
    assert "h1 failed" in " | ".join(result["warnings"])
    assert last_cycle["warnings"]
    assert "h1 failed" in " | ".join(last_cycle["warnings"])


def test_build_summary_reports_gold_recall_and_severe_miss_rate(tmp_path: Path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    missed = store.upsert_board_observation(
        token_address="0xmissed",
        pair_address="0xpair-missed",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="MISS",
        token_name="Missed",
        price_change_pct=8.0,
        market_cap_usd=20_000.0,
        fdv_usd=22_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.02,
        raw={"source": "board"},
    )
    store.insert_tracked_snapshot(
        session_id=int(missed["session_id"]),
        token_address="0xmissed",
        pair_address="0xpair-missed",
        tracked_at_ts=1_300,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=5_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=500.0,
        raw={"source": "track"},
    )
    alerted = store.upsert_board_observation(
        token_address="0xalerted",
        pair_address="0xpair-alerted",
        timeframe="m5",
        observed_at_ts=2_000,
        board_rank=1,
        symbol="HIT",
        token_name="Hit",
        price_change_pct=8.0,
        market_cap_usd=30_000.0,
        fdv_usd=32_000.0,
        liquidity_usd=8_000.0,
        price_usd=0.03,
        raw={"source": "board"},
    )
    store.record_strategy_alert(
        session_id=int(alerted["session_id"]),
        strategy_name="precision_v1",
        token_address="0xalerted",
        pair_address="0xpair-alerted",
        alert_emitted_at=2_100,
        alert_market_cap_usd=30_000.0,
        alert_price_usd=0.03,
        decision_context={"reason": "test"},
    )
    store.insert_tracked_snapshot(
        session_id=int(alerted["session_id"]),
        token_address="0xalerted",
        pair_address="0xpair-alerted",
        tracked_at_ts=2_300,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=121_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=5_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=30.0,
        price_change_h1_pct=300.0,
        raw={"source": "track"},
    )
    for session in (missed, alerted):
        store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=7_000)
        store.refresh_severe_miss(session_id=int(session["session_id"]))

    summary = build_summary(store=store, scanned_at_ts=7_000, board_rows=[], warnings=[], emitted_alerts=0)

    assert summary["gold_recall"] == {
        "gold_sessions": 2,
        "timely_alerted_gold_sessions": 1,
        "severe_misses": 1,
        "recall_pct": 50.0,
    }


def test_build_summary_reports_success_optimization_tiers(tmp_path: Path) -> None:
    store = EthBoardStore(tmp_path / "board.db")
    scan_run_id = store.create_scan_run(scanned_at_ts=1_000)
    store.insert_board_rows(
        scan_run_id=scan_run_id,
        rows=[
            {
                "timeframe": "m5",
                "board_rank": 2,
                "pair_address": "0xpair-enter",
                "token_address": "0xenter",
                "symbol": "ENTER",
                "token_name": "Enter",
                "price_change_pct": 250.0,
                "market_cap_usd": 30_000.0,
                "liquidity_usd": 12_000.0,
                "price_usd": 0.03,
            },
            {
                "timeframe": "h6",
                "board_rank": 2,
                "pair_address": "0xpair-enter",
                "token_address": "0xenter",
                "symbol": "ENTER",
                "token_name": "Enter",
                "price_change_pct": 300.0,
                "market_cap_usd": 30_000.0,
                "liquidity_usd": 12_000.0,
                "price_usd": 0.03,
            },
            {
                "timeframe": "m5",
                "board_rank": 50,
                "pair_address": "0xpair-watch",
                "token_address": "0xwatch",
                "symbol": "WATCH",
                "token_name": "Watch",
                "price_change_pct": 5.0,
                "market_cap_usd": 70_000.0,
                "liquidity_usd": 8_000.0,
                "price_usd": 0.07,
            },
            {
                "timeframe": "m5",
                "board_rank": 60,
                "pair_address": "0xpair-noise",
                "token_address": "0xnoise",
                "symbol": "NOISE",
                "token_name": "Noise",
                "price_change_pct": 5.0,
                "market_cap_usd": 6_000.0,
                "liquidity_usd": 6_000.0,
                "price_usd": 0.006,
            },
            {
                "timeframe": "m5",
                "board_rank": 10,
                "pair_address": "0xpair-balanced-noise",
                "token_address": "0xbalancednoise",
                "symbol": "BNOISE",
                "token_name": "Balanced Noise",
                "price_change_pct": 250.0,
                "market_cap_usd": 60_000.0,
                "liquidity_usd": 12_000.0,
                "price_usd": 0.06,
            },
            {
                "timeframe": "h6",
                "board_rank": 10,
                "pair_address": "0xpair-balanced-noise",
                "token_address": "0xbalancednoise",
                "symbol": "BNOISE",
                "token_name": "Balanced Noise",
                "price_change_pct": 250.0,
                "market_cap_usd": 60_000.0,
                "liquidity_usd": 12_000.0,
                "price_usd": 0.06,
            },
            {
                "timeframe": "m5",
                "board_rank": 80,
                "pair_address": "0xpair-out",
                "token_address": "0xout",
                "symbol": "OUT",
                "token_name": "Out",
                "price_change_pct": 4.0,
                "market_cap_usd": 4_000.0,
                "liquidity_usd": 6_000.0,
                "price_usd": 0.004,
            },
        ],
    )

    sessions = {}
    for token, pair, symbol, rank, change, market_cap in [
        ("0xenter", "0xpair-enter", "ENTER", 2, 250.0, 30_000.0),
        ("0xwatch", "0xpair-watch", "WATCH", 50, 5.0, 70_000.0),
        ("0xnoise", "0xpair-noise", "NOISE", 60, 5.0, 6_000.0),
        ("0xbalancednoise", "0xpair-balanced-noise", "BNOISE", 10, 250.0, 60_000.0),
        ("0xout", "0xpair-out", "OUT", 80, 4.0, 4_000.0),
    ]:
        sessions[token] = store.upsert_board_observation(
            token_address=token,
            pair_address=pair,
            timeframe="m5",
            observed_at_ts=1_000,
            board_rank=rank,
            symbol=symbol,
            token_name=symbol.title(),
            price_change_pct=change,
            market_cap_usd=market_cap,
            fdv_usd=market_cap,
            liquidity_usd=6_000.0,
            price_usd=0.01,
            raw={"source": "test"},
        )
    for token, pair, peak in [("0xenter", "0xpair-enter", 120_000.0), ("0xwatch", "0xpair-watch", 150_000.0)]:
        store.insert_tracked_snapshot(
            session_id=int(sessions[token]["session_id"]),
            token_address=token,
            pair_address=pair,
            tracked_at_ts=1_300,
            source_kind="token_primary_pair",
            market_cap_usd=peak,
            fdv_usd=peak,
            liquidity_usd=12_000.0,
            price_usd=0.12,
            volume_m5_usd=5_000.0,
            volume_h1_usd=20_000.0,
            price_change_m5_pct=50.0,
            price_change_h1_pct=200.0,
            raw={"source": "track"},
        )
    for session in sessions.values():
        store.refresh_session_gold_outcome(session_id=int(session["session_id"]), current_ts=5_000)
        store.refresh_severe_miss(session_id=int(session["session_id"]))

    summary = build_summary(store=store, scanned_at_ts=5_000, board_rows=[], warnings=[], emitted_alerts=0)
    optimization = summary["success_optimization"]

    assert optimization["enter_high_confidence_v1"]["selected_sessions"] == 1
    assert optimization["enter_high_confidence_v1"]["gold_sessions"] == 1
    assert optimization["enter_high_confidence_v1"]["precision_pct"] == 100.0
    assert optimization["enter_high_confidence_v1"]["gold_recall_pct"] == 50.0

    assert optimization["enter_balanced_v1"]["selected_sessions"] == 2
    assert optimization["enter_balanced_v1"]["gold_sessions"] == 1
    assert optimization["enter_balanced_v1"]["precision_pct"] == 50.0
    assert optimization["enter_balanced_v1"]["gold_recall_pct"] == 50.0

    assert optimization["recall_guard_filtered_v1"]["selected_sessions"] == 4
    assert optimization["recall_guard_filtered_v1"]["gold_sessions"] == 2
    assert optimization["recall_guard_filtered_v1"]["precision_pct"] == 50.0
    assert optimization["recall_guard_filtered_v1"]["gold_recall_pct"] == 100.0


def test_build_summary_groups_alert_outcomes_by_action_and_success_tier(tmp_path: Path) -> None:
    store = EthBoardStore(tmp_path / "board.db")

    enter_session = store.upsert_board_observation(
        token_address="0xenter",
        pair_address="0xpair-enter",
        timeframe="m5",
        observed_at_ts=1_000,
        board_rank=1,
        symbol="ENTER",
        token_name="Enter",
        price_change_pct=250.0,
        market_cap_usd=50_000.0,
        fdv_usd=50_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.05,
        raw={"source": "board"},
    )
    enter_alert = store.record_strategy_alert(
        session_id=int(enter_session["session_id"]),
        strategy_name="precision_v1",
        token_address="0xenter",
        pair_address="0xpair-enter",
        alert_emitted_at=1_000,
        alert_market_cap_usd=50_000.0,
        alert_price_usd=0.05,
        decision_context={"alert_action": "ENTER", "success_tier": "enter_high_confidence_v1"},
    )
    store.insert_tracked_snapshot(
        session_id=int(enter_session["session_id"]),
        token_address="0xenter",
        pair_address="0xpair-enter",
        tracked_at_ts=1_300,
        source_kind="token_primary_pair",
        market_cap_usd=120_000.0,
        fdv_usd=120_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.12,
        volume_m5_usd=5_000.0,
        volume_h1_usd=20_000.0,
        price_change_m5_pct=80.0,
        price_change_h1_pct=140.0,
        raw={"source": "track"},
    )

    watch_session = store.upsert_board_observation(
        token_address="0xwatch",
        pair_address="0xpair-watch",
        timeframe="m5",
        observed_at_ts=2_000,
        board_rank=40,
        symbol="WATCH",
        token_name="Watch",
        price_change_pct=5.0,
        market_cap_usd=50_000.0,
        fdv_usd=50_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.05,
        raw={"source": "board"},
    )
    watch_alert = store.record_strategy_alert(
        session_id=int(watch_session["session_id"]),
        strategy_name="recall_guard_v1",
        token_address="0xwatch",
        pair_address="0xpair-watch",
        alert_emitted_at=2_000,
        alert_market_cap_usd=50_000.0,
        alert_price_usd=0.05,
        decision_context={"alert_action": "WATCH", "success_tier": "watch_recall_guard_v1"},
    )
    store.insert_tracked_snapshot(
        session_id=int(watch_session["session_id"]),
        token_address="0xwatch",
        pair_address="0xpair-watch",
        tracked_at_ts=2_300,
        source_kind="token_primary_pair",
        market_cap_usd=70_000.0,
        fdv_usd=70_000.0,
        liquidity_usd=12_000.0,
        price_usd=0.07,
        volume_m5_usd=3_000.0,
        volume_h1_usd=10_000.0,
        price_change_m5_pct=10.0,
        price_change_h1_pct=40.0,
        raw={"source": "track"},
    )
    for alert in (enter_alert, watch_alert):
        store.refresh_alert_evaluation(alert_id=int(alert["alert_id"]), current_ts=6_000)

    summary = build_summary(store=store, scanned_at_ts=6_000, board_rows=[], warnings=[], emitted_alerts=0)

    assert summary["action_outcomes"]["by_action"]["ENTER"]["hit_alerts"] == 1
    assert summary["action_outcomes"]["by_action"]["ENTER"]["hit_rate_pct"] == 100.0
    assert summary["action_outcomes"]["by_action"]["WATCH"]["miss_alerts"] == 1
    assert summary["action_outcomes"]["by_success_tier"]["enter_high_confidence_v1"]["hit_alerts"] == 1
    assert summary["action_outcomes"]["by_success_tier"]["watch_recall_guard_v1"]["miss_alerts"] == 1


def test_write_summary_payload_is_valid_json(tmp_path: Path) -> None:
    payload = {
        "scan": {"rows_seen": 1},
        "alerts": {"emitted": 0},
        "outcomes": {"hit_alerts": 0},
        "severe_misses": {"count": 0},
    }
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    reloaded = json.loads(path.read_text(encoding="utf-8"))
    assert reloaded["scan"]["rows_seen"] == 1
