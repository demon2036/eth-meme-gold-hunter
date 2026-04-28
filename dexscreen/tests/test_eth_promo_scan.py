from dexscreen.eth_promo_scan import (
    latest_event_for_token,
    merge_events_by_token,
    render_html,
    sort_promo_rows,
)


def test_latest_event_for_token_prefers_newest_boost_over_profile_order() -> None:
    token = "0xabc"
    events = latest_event_for_token(
        token_address=token,
        profile_updated_at="2026-04-23T06:27:19.497Z",
        orders_payload={
            "orders": [
                {"type": "tokenProfile", "status": "approved", "paymentTimestamp": 1776924298310},
                {"type": "tokenAd", "status": "approved", "paymentTimestamp": 1776925000000},
            ],
            "boosts": [
                {"amount": 10, "paymentTimestamp": 1776926000000},
            ],
        },
    )

    assert events[0]["event_type"] == "boost"
    assert events[0]["event_ts_ms"] == 1776926000000
    assert events[1]["event_type"] == "profileUpdate"
    assert events[2]["event_type"] == "tokenAd"
    assert events[3]["event_type"] == "tokenProfile"


def test_merge_events_by_token_keeps_latest_event_per_token() -> None:
    profile_items = [
        {"chainId": "ethereum", "tokenAddress": "0xAAA", "updatedAt": "2026-04-23T06:00:00.000Z"},
        {"chainId": "solana", "tokenAddress": "sol", "updatedAt": "2026-04-23T07:00:00.000Z"},
    ]
    boost_items = [
        {"chainId": "ethereum", "tokenAddress": "0xaaa", "amount": 10},
        {"chainId": "ethereum", "tokenAddress": "0xBBB", "amount": 50},
    ]
    orders_by_token = {
        "0xaaa": {"orders": [], "boosts": [{"amount": 10, "paymentTimestamp": 1776927000000}]},
        "0xbbb": {"orders": [{"type": "tokenProfile", "status": "approved", "paymentTimestamp": 1776926500000}], "boosts": []},
    }

    rows = merge_events_by_token(profile_items, boost_items, orders_by_token)

    assert [row["token_address"] for row in rows] == ["0xaaa", "0xbbb"]
    assert rows[0]["latest_event"]["event_type"] == "boost"
    assert rows[1]["latest_event"]["event_type"] == "tokenProfile"


def test_sort_promo_rows_orders_by_latest_event_desc() -> None:
    rows = [
        {"token_address": "0xold", "latest_event": {"event_ts_ms": 1000}},
        {"token_address": "0xnew", "latest_event": {"event_ts_ms": 2000}},
    ]

    assert [row["token_address"] for row in sort_promo_rows(rows)] == ["0xnew", "0xold"]


def test_sort_promo_rows_prioritizes_active_kol_holders_before_event_time() -> None:
    rows = [
        {"token_address": "0xold", "has_kol_holders": False, "kol_hold_count": 0, "kols": 0, "latest_event": {"event_ts_ms": 3000}},
        {"token_address": "0xnew", "has_kol_holders": True, "kol_hold_count": 1, "kols": 8, "latest_event": {"event_ts_ms": 1000}},
    ]

    assert [row["token_address"] for row in sort_promo_rows(rows)] == ["0xnew", "0xold"]


def test_render_html_includes_kol_holding_column() -> None:
    result = {
        "scanned_at_utc": "2026-04-24T00:00:00+00:00",
        "matches": [
            {
                "token_address": "0xabc",
                "symbol": "AAA",
                "latest_event": {"event_type": "boost", "event_time": "2026-04-24T00:00:00+00:00", "status": "paid"},
                "market_cap_usd": 1000,
                "liquidity_usd": 500,
                "m5_change_pct": 1.2,
                "h1_change_pct": 2.3,
                "boost_amount": 10,
                "boost_total_amount": 20,
                "description": "desc",
                "url": "https://example.com",
                "has_kol_holders": True,
                "kol_hold_count": 2,
                "kols": 8,
            }
        ],
    }

    rendered = render_html(result)

    assert "KOL" in rendered
    assert "持有 2 / 总数 8" in rendered
