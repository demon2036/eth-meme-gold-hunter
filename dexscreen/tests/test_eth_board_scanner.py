from __future__ import annotations

import json

from dexscreen.eth_board_scanner import (
    build_rank_url,
    extract_server_data_blob,
    load_server_data,
    positive_board_rows_from_html,
)


def _pair(
    symbol: str,
    pair_address: str,
    token_address: str,
    *,
    m5: float | None,
    h1: float | None,
    h6: float | None,
    market_cap: float | None = 10_000.0,
    fdv: float | None = 12_000.0,
    liquidity: float | None = 5_000.0,
) -> dict:
    return {
        "chainId": "ethereum",
        "dexId": "uniswap",
        "pairAddress": pair_address,
        "baseToken": {
            "symbol": symbol,
            "address": token_address,
            "name": f"{symbol} Token",
        },
        "quoteToken": {"symbol": "WETH", "address": "0xweth"},
        "priceUsd": "0.01",
        "priceChange": {"m5": m5, "h1": h1, "h6": h6},
        "liquidity": {"usd": liquidity},
        "marketCap": market_cap,
        "fdv": fdv,
        "url": f"https://dexscreener.com/ethereum/{pair_address}",
    }


def _platform_html(*, pairs: list[dict]) -> str:
    payload = {
        "route": {
            "id": "platform",
            "platformId": "ethereum",
            "page": 1,
            "data": {
                "dexScreenerData": {
                    "schemaVersion": "1.4.0",
                    "pairs": pairs,
                }
            },
        }
    }
    return f"<script>window.__SERVER_DATA = {json.dumps(payload)};</script>"


def test_build_rank_url_uses_expected_rankby_values() -> None:
    assert build_rank_url("m5") == "https://dexscreener.com/ethereum?rankBy=priceChangeM5&embed=1"
    assert build_rank_url("h1") == "https://dexscreener.com/ethereum?rankBy=priceChangeH1&embed=1"
    assert build_rank_url("h6") == "https://dexscreener.com/ethereum?rankBy=priceChangeH6&embed=1"


def test_extract_server_data_blob_finds_window_server_data() -> None:
    html = '<script>window.__SERVER_DATA = {"route": {"timeframe": "h24"}};</script>'
    assert extract_server_data_blob(html) == '{"route": {"timeframe": "h24"}}'


def test_load_server_data_normalizes_undefined_and_new_url() -> None:
    blob = '{"route":{"data":{"x":undefined,"img":new URL("https://x.example"),"endDate":new Date("2026-04-25T23:15:59.411Z")}}}'
    payload = load_server_data(blob)
    assert payload["route"]["data"]["x"] is None
    assert payload["route"]["data"]["img"] == "https://x.example"
    assert payload["route"]["data"]["endDate"] == "2026-04-25T23:15:59.411Z"


def test_positive_board_rows_from_html_filters_by_timeframe_specific_change() -> None:
    html = _platform_html(
        pairs=[
            _pair("AAA", "0xpair1", "0xtoken1", m5=4.2, h1=1.0, h6=1.0),
            _pair("BBB", "0xpair2", "0xtoken2", m5=2.9, h1=8.0, h6=1.0),
            _pair("CCC", "0xpair3", "0xtoken3", m5=1.0, h1=1.0, h6=12.0),
        ]
    )

    m5_rows = positive_board_rows_from_html(html, timeframe="m5", scanned_at_ts=1_000)
    h1_rows = positive_board_rows_from_html(html, timeframe="h1", scanned_at_ts=1_000)
    h6_rows = positive_board_rows_from_html(html, timeframe="h6", scanned_at_ts=1_000)

    assert [row.symbol for row in m5_rows] == ["AAA"]
    assert [row.symbol for row in h1_rows] == ["BBB"]
    assert [row.symbol for row in h6_rows] == ["CCC"]


def test_positive_board_rows_keep_market_cap_and_fdv_separate() -> None:
    html = _platform_html(
        pairs=[
            _pair("AAA", "0xpair1", "0xtoken1", m5=4.2, h1=1.0, h6=1.0, market_cap=15_000.0, fdv=17_000.0),
            _pair("BBB", "0xpair2", "0xtoken2", m5=5.0, h1=1.0, h6=1.0, market_cap=None, fdv=20_000.0),
        ]
    )

    rows = positive_board_rows_from_html(html, timeframe="m5", scanned_at_ts=1_000)

    assert rows[0].market_cap_usd == 15_000.0
    assert rows[0].fdv_usd == 17_000.0
    assert rows[1].market_cap_usd is None
    assert rows[1].fdv_usd == 20_000.0
