from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_merge_candidate_rows_promotes_h1_rank_candidate_without_ignition() -> None:
    token = "0x6161616161616161616161616161616161616161"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={"matches": []},
        movers={"matches": [], "movers": []},
        board_rankings={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-h1-rank",
                    "symbol": "RANKH1",
                    "report_gate_source": "dex_rank_h1",
                    "timeframe": "h1",
                    "board_rank": 3,
                    "market_cap_usd": 88_000,
                    "liquidity_usd": 24_000,
                    "m5_change_pct": 18.0,
                    "h1_change_pct": 130.0,
                    "h6_change_pct": 180.0,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 5,
                    "holder_count": 188,
                }
            ]
        },
    )

    row = board[0]
    assert row["source_tags"] == ["board_rank"]
    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert row["report_gate_source"] == "LATE_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_rank_h1", "LATE_GOLD_WATCH"]
    assert row["late_gold_reason"] == "holder_gt_100_change_gte_100pct_without_enter_100"
    assert row_passes_enter_100_gate(row) is False

def test_late_gold_watch_rows_are_not_formal_alert_eligible_without_strict_enter_100() -> None:
    row = {
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "LATE_GOLD_WATCH",
        "report_gate_source": "LATE_GOLD_WATCH",
        "report_gate_hits": ["dex_rank_h1", "LATE_GOLD_WATCH"],
    }

    assert row_is_formal_alert_eligible(row) is False

def test_board_rank_debot_enrichment_cache_preserves_fresh_market_data(monkeypatch) -> None:
    from dexscreen import live_monitor as lm

    token = "0x7272727272727272727272727272727272727272"
    lm._DEBOT_ENRICH_CACHE.clear()
    calls: list[list[dict]] = []

    def fake_enrich(rows: list[dict], **_: object) -> list[dict]:
        calls.append([dict(row) for row in rows])
        return [
            {
                **row,
                "holder_count": 188,
                "kols": 4,
                "kol_hold_count": 2,
                "smart_wallet_count": 0,
                "report_priority_score": 4,
                "has_kol_holders": True,
                "debot_status": "ok",
                "debot_url": f"https://app.debot.ai/token/eth/{row['token']}",
            }
            for row in rows
        ]

    monkeypatch.setattr(lm, "enrich_rows_with_debot_kol", fake_enrich)

    first = lm.enrich_rows_with_cached_debot(
        [{"token": token, "symbol": "CACHE", "market_cap_usd": 20_000}],
        chain="eth",
        token_key="token",
        now_ts=100,
    )
    second = lm.enrich_rows_with_cached_debot(
        [{"token": token, "symbol": "CACHE", "market_cap_usd": 40_000}],
        chain="eth",
        token_key="token",
        now_ts=120,
    )

    assert len(calls) == 1
    assert first[0]["holder_count"] == 188
    assert second[0]["holder_count"] == 188
    assert second[0]["market_cap_usd"] == 40_000

def test_persist_live_board_snapshot_fetches_missing_holder_from_cached_debot(monkeypatch, tmp_path) -> None:
    from dexscreen import live_monitor as lm
    from dexscreen.store import DexscreenStore

    store = DexscreenStore(tmp_path / "dexscreen.db")
    calls: list[dict[str, object]] = []

    def fake_enrich(rows: list[dict], **kwargs: object) -> list[dict]:
        calls.append({"rows": [dict(row) for row in rows], "kwargs": dict(kwargs)})
        return [
            {
                **dict(rows[0]),
                "holder_count": 233,
                "debot_status": "ok",
                "debot_url": "https://app.debot.ai/token/eth/0xtoken-miss",
            }
        ]

    monkeypatch.setattr(lm, "enrich_rows_with_debot_kol", fake_enrich)
    lm._DEBOT_ENRICH_CACHE.clear()

    item = {
        "token_address": "0xtoken-miss",
        "pair_address": "0xpair-miss",
        "symbol": "MISS",
        "name": "Missing Holder",
        "price_usd": 1.25,
        "market_cap_usd": 15_000.0,
        "fdv_usd": 15_000.0,
        "liquidity_usd": 8_000.0,
        "volume_m5_usd": 500.0,
        "volume_h1_usd": 1_000.0,
        "m5_change_pct": 20.0,
        "h1_change_pct": 40.0,
        "h6_change_pct": 60.0,
        "m5_buys": 4,
        "m5_sells": 1,
        "source_tags": ["ignition"],
        "report_gate_source": "dex_ignition",
    }

    lm._persist_live_board_snapshot(
        store=store,
        item=item,
        pair_address="0xpair-miss",
        current_ts=1_000,
    )

    snapshot = store.find_latest_snapshot_in_window(pool_address="0xpair-miss", min_ts=0, max_ts=2_000)
    assert len(calls) == 1
    assert snapshot is not None
    assert snapshot["holder_count"] == 233
    raw = json.loads(snapshot["raw_json"])
    assert raw["holder_count"] == 233


def test_persist_live_board_snapshot_skips_debot_when_holder_already_present(monkeypatch, tmp_path) -> None:
    from dexscreen import live_monitor as lm
    from dexscreen.store import DexscreenStore

    store = DexscreenStore(tmp_path / "dexscreen.db")
    called = False

    def fake_enrich(rows: list[dict], **kwargs: object) -> list[dict]:
        nonlocal called
        called = True
        return rows

    monkeypatch.setattr(lm, "enrich_rows_with_debot_kol", fake_enrich)
    lm._DEBOT_ENRICH_CACHE.clear()

    item = {
        "token_address": "0xtoken-hit",
        "pair_address": "0xpair-hit",
        "symbol": "HIT",
        "name": "Has Holder",
        "price_usd": 2.0,
        "market_cap_usd": 22_000.0,
        "fdv_usd": 22_000.0,
        "liquidity_usd": 9_000.0,
        "volume_m5_usd": 600.0,
        "volume_h1_usd": 1_200.0,
        "m5_change_pct": 10.0,
        "h1_change_pct": 20.0,
        "h6_change_pct": 30.0,
        "m5_buys": 3,
        "m5_sells": 1,
        "holder_count": 144,
        "source_tags": ["board_rank"],
        "report_gate_source": "dex_rank_h1",
    }

    lm._persist_live_board_snapshot(
        store=store,
        item=item,
        pair_address="0xpair-hit",
        current_ts=1_000,
    )

    snapshot = store.find_latest_snapshot_in_window(pool_address="0xpair-hit", min_ts=0, max_ts=2_000)
    assert called is False
    assert snapshot is not None
    assert snapshot["holder_count"] == 144
    raw = json.loads(snapshot["raw_json"])
    assert raw["holder_count"] == 144

def test_merge_candidate_rows_promotes_enter_100_after_one_minute_diff_merge() -> None:
    token = "0x6060606060606060606060606060606060606060"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-25T09:21:49+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-enter100",
                    "symbol": "NM",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 11_964,
                    "liquidity_usd": 10_548.34,
                    "m5_change_pct": 80.0,
                    "m5_buys": 10,
                    "kols": 0,
                    "holder_count": 101,
                }
            ],
        },
        movers={
            "generated_at": 1777108909,
            "movers": [
                {
                    "token_address": token,
                    "pool_address": "0xpair-enter100",
                    "symbol": "NM",
                    "one_minute_diff_pct": 81.239,
                    "m5_change_pct": 80.0,
                    "tx_buys_m5": 10,
                    "market_cap_usd": 11_964,
                    "liquidity_usd": 10_548.34,
                    "kols": 0,
                    "holder_count": 101,
                }
            ],
        },
    )

    row = board[0]
    assert row["alert_eligible"] is True
    assert row["report_gate_source"] == "ENTER_100"
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_hits"] == ["dex_ignition", "dex_mover_1m", "ENTER_100"]
    assert row["report_gate"]["observed_market_cap_usd"] == 11_964
    assert row["report_gate"]["observed_one_minute_diff_pct"] == 81.239

def test_formal_alert_eligibility_requires_enter_100() -> None:
    old_broad_gate = {
        "report_eligible": True,
        "alert_eligible": True,
        "report_gate_source": "dex_mover_1m",
        "report_gate_hits": ["dex_mover_1m"],
    }
    enter_100_gate = {
        "report_eligible": True,
        "alert_eligible": True,
        "alert_action": "ENTER_100",
        "report_gate_source": "ENTER_100",
        "report_gate_hits": ["dex_ignition", "ENTER_100"],
    }

    assert row_is_formal_alert_eligible(old_broad_gate) is False
    assert row_is_formal_alert_eligible(enter_100_gate) is True

def test_merge_candidate_rows_marks_unknown_holder_gold_watch_for_strong_low_mc_candidate() -> None:
    token = "0x6161616161616161616161616161616161616161"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-25T09:21:49+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-shadow",
                    "symbol": "WATCHME",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 42_000,
                    "liquidity_usd": 18_000,
                    "m5_change_pct": 120.0,
                    "one_minute_diff_pct": 12.0,
                    "m5_buys": 8,
                    "kols": 0,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row_passes_enter_100_gate(row) is False
    assert row["alert_eligible"] is True
    assert row["alert_action"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_source"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_ignition", "UNKNOWN_HOLDER_GOLD_WATCH"]
    assert row["forward_audit_action"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["forward_audit_reason"] == "unknown_holder_strong_momentum_low_mc"
    assert "holder_count_unknown" in enter_100_blockers(row)
    assert row_is_formal_alert_eligible(row) is False

def test_merge_candidate_rows_marks_unknown_holder_gold_watch_for_rank_only_ddp_shape() -> None:
    token = "0x4c8911e473106d22287029b295f721581b160bbd"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={"matches": []},
        movers={"matches": [], "movers": []},
        board_rankings={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-ddp",
                    "symbol": "DDP",
                    "report_gate_source": "dex_rank_m5",
                    "timeframe": "m5",
                    "market_cap_usd": 5_871,
                    "liquidity_usd": 7_505.32,
                    "m5_change_pct": 147.0,
                    "h1_change_pct": 147.0,
                    "h6_change_pct": 147.0,
                    "m5_buys": 57,
                }
            ]
        },
    )

    row = board[0]
    assert row["alert_action"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_source"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_rank_m5", "UNKNOWN_HOLDER_GOLD_WATCH"]
    assert row["forward_audit_reason"] == "unknown_holder_strong_momentum_low_mc"

def test_merge_candidate_rows_marks_pre_holder_gold_watch_for_strong_low_holder_candidate() -> None:
    token = "0x5959595959595959595959595959595959595959"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-26T09:32:00+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-preholder",
                    "symbol": "PREHOLD",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "market_cap_usd": 52_231,
                    "liquidity_usd": 20_000,
                    "m5_change_pct": 475.0,
                    "h1_change_pct": 475.0,
                    "h6_change_pct": 475.0,
                    "one_minute_diff_pct": 80.0,
                    "m5_buys": 24,
                    "holder_count": 32,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row_passes_enter_100_gate(row) is False
    assert row["alert_eligible"] is True
    assert row["alert_action"] == "PRE_HOLDER_GOLD_WATCH"
    assert row["report_gate_source"] == "PRE_HOLDER_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_ignition", "PRE_HOLDER_GOLD_WATCH"]
    assert row["forward_audit_action"] == "PRE_HOLDER_GOLD_WATCH"
    assert row["forward_audit_reason"] == "pre_holder_strong_momentum_low_mc"
    assert row_is_formal_alert_eligible(row) is False

def test_merge_candidate_rows_marks_late_gold_watch_for_100k_holder_candidate() -> None:
    token = "0x7171717171717171717171717171717171717171"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-25T09:21:49+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-late-gold",
                    "symbol": "LATE",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 125_000,
                    "liquidity_usd": 24_000,
                    "m5_change_pct": 35.0,
                    "h1_change_pct": 130.0,
                    "h6_change_pct": 210.0,
                    "one_minute_diff_pct": 4.0,
                    "m5_buys": 4,
                    "holder_count": 155,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row_passes_enter_100_gate(row) is False
    assert row["alert_eligible"] is True
    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert row["report_gate_source"] == "LATE_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_ignition", "LATE_GOLD_WATCH"]
    assert row["late_gold_reason"] == "holder_gt_100_market_cap_gte_100k_without_enter_100"


def test_merge_candidate_rows_promotes_enter_100_for_holder_confirmed_sub100k_h1_bridge() -> None:
    token = "0xbabebabebabebabebabebabebabebabebabebabe"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={"matches": []},
        movers={"matches": [], "movers": []},
        board_rankings={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-sub100k-bridge",
                    "symbol": "BELKA",
                    "report_gate_source": "dex_rank_h1",
                    "timeframe": "h1",
                    "board_rank": 4,
                    "market_cap_usd": 73_997,
                    "liquidity_usd": 26_594.38,
                    "m5_change_pct": 60.59,
                    "h1_change_pct": 154.0,
                    "h6_change_pct": 154.0,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 11,
                    "holder_count": 114,
                }
            ]
        },
    )

    row = board[0]
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["report_gate_hits"] == ["dex_rank_h1", "ENTER_100"]
    assert row_passes_enter_100_gate(row) is True
    assert row_is_formal_alert_eligible(row) is True


def test_merge_candidate_rows_promotes_enter_100_for_ignition_only_holder_ready_sub100k_h6_bridge() -> None:
    token = "0xfuckfuckfuckfuckfuckfuckfuckfuckfuckf001"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-fuck-bridge",
                    "symbol": "FUCK",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "market_cap_usd": 95_226.0,
                    "liquidity_usd": 13_548.87,
                    "m5_change_pct": 50.78,
                    "h1_change_pct": 50.78,
                    "h6_change_pct": 50.78,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 5,
                    "holder_count": 4_672,
                }
            ]
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["report_gate_hits"] == ["dex_ignition", "ENTER_100"]
    assert row_passes_enter_100_gate(row) is True
    assert row_is_formal_alert_eligible(row) is True


def test_merge_candidate_rows_promotes_enter_100_for_ignition_only_slow_h6_continuation_bridge() -> None:
    token = "0xmanymanymanymanymanymanymanymanymany001"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-many-bridge",
                    "symbol": "MANY",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "market_cap_usd": 97_873.0,
                    "liquidity_usd": 33_611.62,
                    "m5_change_pct": 16.13,
                    "h1_change_pct": 27.66,
                    "h6_change_pct": 83.97,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 7,
                    "holder_count": 799,
                }
            ]
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["report_gate_hits"] == ["dex_ignition", "ENTER_100"]
    assert row_passes_enter_100_gate(row) is True
    assert row_is_formal_alert_eligible(row) is True


def test_merge_candidate_rows_promotes_enter_100_for_ignition_only_low_midcap_slow_h6_bridge() -> None:
    token = "0xgmgmgmgmgmgmgmgmgmgmgmgmgmgmgmgmgmgm0001"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-gm-bridge",
                    "symbol": "GM",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "market_cap_usd": 43_739.0,
                    "liquidity_usd": 20_414.96,
                    "m5_change_pct": 17.3,
                    "h1_change_pct": 65.91,
                    "h6_change_pct": 81.1,
                    "one_minute_diff_pct": 0.0,
                    "m5_buys": 6,
                    "holder_count": 171,
                }
            ]
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["alert_action"] == "ENTER_100"
    assert row["report_gate_source"] == "ENTER_100"
    assert row["report_gate_hits"] == ["dex_ignition", "ENTER_100"]
    assert row_passes_enter_100_gate(row) is True
    assert row_is_formal_alert_eligible(row) is True

def test_merge_candidate_rows_marks_already_100pct_change_as_late_not_enter_100() -> None:
    token = "0x8181818181818181818181818181818181818181"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-26T06:11:33+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair-luci-like",
                    "symbol": "ALREADY100",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "market_cap_usd": 16_457,
                    "liquidity_usd": 16_024.23,
                    "m5_change_pct": 126.0,
                    "h1_change_pct": 126.0,
                    "h6_change_pct": 126.0,
                    "one_minute_diff_pct": 48.22,
                    "m5_buys": 27,
                    "holder_count": 308,
                    "kols": 1,
                    "kol_hold_count": 1,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row_passes_enter_100_gate(row) is False
    assert row["alert_action"] == "LATE_GOLD_WATCH"
    assert row["report_gate_source"] == "LATE_GOLD_WATCH"
    assert row["late_gold_reason"] == "holder_gt_100_change_gte_100pct_without_enter_100"
