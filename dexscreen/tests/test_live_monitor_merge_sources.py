from dexscreen.tests.live_monitor_support import *  # noqa: F401,F403


def test_merge_candidate_rows_merges_sources_and_preserves_promo_trigger() -> None:
    promo = {
        "scanned_at_utc": "2026-04-24T12:00:00+00:00",
        "matches": [
            {
                "token_address": PROMO_TOKEN,
                "pair": "0xaaaa",
                "symbol": "GEORGE",
                "name": "George",
                "url": "https://dex/promo",
                "description": "promo-desc",
                "kols": 9,
                "kol_hold_count": 3,
                "has_kol_holders": True,
                "market_cap_usd": 100_000,
                "liquidity_usd": 20_000,
                "m5_change_pct": 10.0,
                "h1_change_pct": 100.0,
                "latest_event": {
                    "event_type": "profileUpdate",
                    "event_time": "2026-04-24T11:59:00+00:00",
                    "event_ts_ms": 1777031940000,
                },
            }
        ],
    }
    ignition = {
        "scanned_at_utc": "2026-04-24T12:00:00+00:00",
        "matches": [
            {
                "token": PROMO_TOKEN,
                "pair": "0xbbbb",
                "symbol": "GEORGE",
                "name": "George",
                "url": "https://dex/ignition",
                "kols": 12,
                "kol_hold_count": 1,
                "has_kol_holders": True,
                "market_cap_usd": 90_000,
                "liquidity_usd": 25_000,
                "volume_m5_usd": 8_000,
                "m5_change_pct": 20.0,
                "h1_change_pct": 200.0,
                "m5_buys": 12,
                "m5_sells": 5,
            },
            {
                "token": IGNITION_TOKEN,
                "pair": "0xcccc",
                "symbol": "DU",
                "name": "DU",
                "url": "https://dex/du",
                "kols": 0,
                "kol_hold_count": 0,
                "has_kol_holders": False,
                "market_cap_usd": 50_000,
                "liquidity_usd": 10_000,
                "volume_m5_usd": 4_000,
                "m5_change_pct": 30.0,
                "h1_change_pct": 300.0,
                "m5_buys": 8,
                "m5_sells": 1,
            },
        ],
    }
    movers = {
        "generated_at": 1777032000,
        "count": 1,
        "movers": [
            {
                "token_address": PROMO_TOKEN,
                "pool_address": "0xdddd",
                "symbol": "GEORGE",
                "token_name": "George",
                "current_price_usd": 0.1,
                "market_cap_usd": 110_000,
                "liquidity_usd": 30_000,
                "volume_m5_usd": 9_000,
                "one_minute_diff_pct": 40.0,
                "kols": 8,
                "kol_hold_count": 2,
                "has_kol_holders": True,
            }
        ],
    }

    board = merge_candidate_rows(promo=promo, ignition=ignition, movers=movers)

    assert [row["token_address"] for row in board] == [PROMO_TOKEN, IGNITION_TOKEN]
    george = board[0]
    assert george["source_tags"] == ["ignition", "movers", "promo"]
    assert george["latest_event_type"] == "mover"
    assert george["latest_event_time"] == "2026-04-24T12:00:00+00:00"
    assert george["kols"] == 12
    assert george["kol_hold_count"] == 3
    assert george["liquidity_usd"] == 30_000
    assert george["one_minute_diff_pct"] == 40.0
    assert george["report_eligible"] is True
    assert george["report_gate_source"] == "dex_mover_1m"
    assert george["report_gate_hits"] == ["dex_mover_1m"]

def test_merge_candidate_rows_marks_only_dex_ignition_matches_report_eligible() -> None:
    promo_token = "0x3333333333333333333333333333333333333333"
    mover_token = "0x4444444444444444444444444444444444444444"
    ignition_token = "0x5555555555555555555555555555555555555555"

    board = merge_candidate_rows(
        promo={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [{"token_address": promo_token, "symbol": "PROMO"}],
        },
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": ignition_token,
                    "symbol": "FIRE",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                }
            ],
        },
        movers={
            "generated_at": 1777032000,
            "movers": [{"token_address": mover_token, "symbol": "MOVE"}],
        },
    )

    by_token = {row["token_address"]: row for row in board}
    assert by_token[promo_token]["report_eligible"] is False
    assert by_token[promo_token]["report_gate_hits"] == []
    assert by_token[mover_token]["report_eligible"] is False
    assert by_token[mover_token]["report_gate_hits"] == []
    assert by_token[ignition_token]["report_eligible"] is True
    assert by_token[ignition_token]["report_gate_source"] == "dex_ignition"
    assert by_token[ignition_token]["report_gate_hits"] == ["dex_ignition"]
    assert by_token[ignition_token]["report_gate"] == {"price_change_m5_gt": 15.0}

def test_merge_candidate_rows_keeps_non_precision_ignition_rows_as_context_only() -> None:
    token = "0x5656565656565656565656565656565656565656"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair",
                    "symbol": "MID",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 50_000,
                    "liquidity_usd": 12_000,
                    "m5_change_pct": 22.0,
                    "m5_buys": 5,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["report_eligible"] is True
    assert row["alert_eligible"] is False
    assert row["report_gate_source"] == "dex_ignition"
    assert row["report_gate_hits"] == ["dex_ignition"]

def test_merge_candidate_rows_promotes_unknown_holder_precision_ignition_to_formal_watch() -> None:
    token = "0x5757575757575757575757575757575757575757"
    board = merge_candidate_rows(
        promo={"matches": []},
        ignition={
            "scanned_at_utc": "2026-04-24T12:00:00+00:00",
            "matches": [
                {
                    "token": token,
                    "pair": "0xpair",
                    "symbol": "STRICT",
                    "report_eligible": True,
                    "report_gate_source": "dex_ignition",
                    "report_gate": {"price_change_m5_gt": 15.0},
                    "market_cap_usd": 11_000,
                    "liquidity_usd": 12_000,
                    "m5_change_pct": 210.0,
                    "m5_buys": 6,
                    "kols": 0,
                }
            ],
        },
        movers={"matches": [], "movers": []},
    )

    row = board[0]
    assert row["report_eligible"] is True
    assert row["alert_eligible"] is True
    assert row["alert_action"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_source"] == "UNKNOWN_HOLDER_GOLD_WATCH"
    assert row["report_gate_hits"] == ["dex_ignition", "dex_ignition_precision", "UNKNOWN_HOLDER_GOLD_WATCH"]
    assert row_is_formal_alert_eligible(row) is False
