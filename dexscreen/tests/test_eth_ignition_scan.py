import requests

from dexscreen.eth_ignition_scan import (
    build_embed_url,
    extract_ethereum_pair_addresses,
    pair_passes_ignition_filter,
    scan_eth_ignition,
    sort_ignition_rows,
)


def test_build_embed_url_uses_dexscreener_eth_m5_filters() -> None:
    assert build_embed_url(min_m5_change=8.0, min_m5_buys=2) == (
        "https://dexscreener.com/ethereum?rankBy=priceChangeM5&min5MBuys=2&min5MChg=8&embed=1"
    )


def test_extract_ethereum_pair_addresses_dedupes_in_order() -> None:
    html = '''
    <a href="/ethereum/0xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"></a>
    <a href="/solana/NotEth"></a>
    <a href="/ethereum/0xBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"></a>
    <a href="/ethereum/0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"></a>
    '''
    assert extract_ethereum_pair_addresses(html) == [
        "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    ]


def _ignition_pair(**overrides):
    pair = {
        "chainId": "ethereum",
        "dexId": "uniswap",
        "pairAddress": "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "baseToken": {"address": "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "symbol": "FIRE", "name": "Fire"},
        "quoteToken": {"symbol": "WETH"},
        "priceUsd": "0.01",
        "priceChange": {"m5": 15.01, "h1": 20},
        "txns": {"m5": {"buys": 2, "sells": 0}},
        "marketCap": 10_000,
        "fdv": 10_000,
        "liquidity": {"usd": 5_000},
        "volume": {"m5": 0, "h1": 100},
        "pairCreatedAt": 0,
        "url": "https://dexscreener.com/ethereum/0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    }
    pair.update(overrides)
    return pair


def test_pair_passes_ignition_filter_matches_approved_hard_gate() -> None:
    assert pair_passes_ignition_filter(_ignition_pair())

    assert not pair_passes_ignition_filter(_ignition_pair(priceChange={"m5": 15.0}))
    assert not pair_passes_ignition_filter(_ignition_pair(liquidity={"usd": 4_999.99}))
    assert not pair_passes_ignition_filter(_ignition_pair(marketCap=9_999.99, fdv=9_999.99))
    assert not pair_passes_ignition_filter(_ignition_pair(txns={"m5": {"buys": 1, "sells": 0}}))


def test_pair_passes_ignition_filter_allows_fdv_fallback_zero_volume_and_no_max_market_cap() -> None:
    assert pair_passes_ignition_filter(_ignition_pair(marketCap=None, fdv=10_000, volume={"m5": 0}))
    assert pair_passes_ignition_filter(_ignition_pair(marketCap=1_000_000, fdv=1_000_000))


def test_scan_eth_ignition_marks_only_matches_report_eligible(monkeypatch) -> None:
    class _FakeResponse:
        def __init__(self, payload=None, text="") -> None:
            self._payload = payload or {}
            self.text = text

        def raise_for_status(self) -> None:
            return None

        def json(self):
            return self._payload

    class _FakeSession:
        def __init__(self) -> None:
            self.headers = {}

        def get(self, url: str, timeout: float):
            if "dexscreener.com/ethereum?" in url:
                return _FakeResponse(
                    text='<a href="/ethereum/0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"></a>'
                )
            return _FakeResponse({"pair": _ignition_pair()})

    monkeypatch.setattr("dexscreen.eth_ignition_scan.requests.Session", _FakeSession)
    monkeypatch.setattr("dexscreen.eth_ignition_scan.enrich_rows_with_debot_kol", lambda rows, **kwargs: rows)

    result = scan_eth_ignition(
        type(
            "Args",
            (),
            {
                "min_m5_change": 15.0,
                "min_m5_buys": 2,
                "min_market_cap": 10_000.0,
                "min_liquidity": 5_000.0,
                "max_pairs": 10,
                "timeout": 1.0,
                "include_fetched": True,
            },
        )()
    )

    assert result["thresholds"] == {
        "min_m5_change": 15.0,
        "min_m5_buys": 2,
        "min_market_cap": 10_000.0,
        "min_liquidity": 5_000.0,
    }
    assert result["matches"][0]["report_eligible"] is True
    assert result["matches"][0]["report_gate_source"] == "dex_ignition"
    assert result["matches"][0]["report_gate"]["price_change_m5_gt"] == 15.0


def test_scan_eth_ignition_skips_pair_fetch_429_and_keeps_other_matches(monkeypatch) -> None:
    bad_pair = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    good_pair = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"

    class _FakeResponse:
        def __init__(self, payload=None, text="", error: Exception | None = None) -> None:
            self._payload = payload or {}
            self.text = text
            self._error = error

        def raise_for_status(self) -> None:
            if self._error is not None:
                raise self._error
            return None

        def json(self):
            return self._payload

    class _FakeSession:
        def __init__(self) -> None:
            self.headers = {}

        def get(self, url: str, timeout: float):
            if "dexscreener.com/ethereum?" in url:
                return _FakeResponse(
                    text=f'<a href="/ethereum/{bad_pair}"></a><a href="/ethereum/{good_pair}"></a>'
                )
            if url.endswith(good_pair):
                return _FakeResponse({"pair": _ignition_pair(pairAddress=good_pair)})
            response = requests.Response()
            response.status_code = 429
            response.url = url
            return _FakeResponse(error=requests.HTTPError(f"429 Client Error: Too Many Requests for url: {url}", response=response))

    monkeypatch.setattr("dexscreen.eth_ignition_scan.requests.Session", _FakeSession)
    monkeypatch.setattr("dexscreen.eth_ignition_scan.enrich_rows_with_debot_kol", lambda rows, **kwargs: rows)

    result = scan_eth_ignition(
        type(
            "Args",
            (),
            {
                "min_m5_change": 15.0,
                "min_m5_buys": 2,
                "min_market_cap": 10_000.0,
                "min_liquidity": 5_000.0,
                "max_pairs": 10,
                "timeout": 1.0,
                "include_fetched": True,
            },
        )()
    )

    assert result["source_pair_count"] == 2
    assert result["fetched_pair_count"] == 1
    assert result["match_count"] == 1
    assert [row["pair"] for row in result["matches"]] == [good_pair]
    assert result["pair_fetch_error_count"] == 1
    assert len(result["warnings"]) == 1
    assert bad_pair in result["warnings"][0]


def test_sort_ignition_rows_prioritizes_wallet_priority_then_dex_strength() -> None:
    rows = [
        {
            "symbol": "LOW",
            "kols": 1,
            "smart_wallet_count": 0,
            "report_priority_score": 1,
            "m5_change_pct": 200.0,
            "m5_buys": 100,
            "volume_m5_usd": 999_999,
            "liquidity_usd": 200_000,
            "market_cap_usd": 20_000,
        },
        {
            "symbol": "SMART",
            "kols": 2,
            "smart_wallet_count": 8,
            "report_priority_score": 8,
            "m5_change_pct": 16.0,
            "m5_buys": 2,
            "volume_m5_usd": 1,
            "liquidity_usd": 5_000,
            "market_cap_usd": 10_000,
        },
        {
            "symbol": "KOL",
            "kols": 8,
            "smart_wallet_count": 1,
            "report_priority_score": 8,
            "m5_change_pct": 30.0,
            "m5_buys": 2,
            "volume_m5_usd": 2,
            "liquidity_usd": 6_000,
            "market_cap_usd": 12_000,
        },
    ]

    assert [row["symbol"] for row in sort_ignition_rows(rows)] == ["KOL", "SMART", "LOW"]


def test_sort_ignition_rows_uses_m5_buys_before_volume_when_wallet_priority_ties() -> None:
    rows = [
        {
            "symbol": "VOL",
            "kols": 1,
            "smart_wallet_count": 0,
            "report_priority_score": 1,
            "m5_change_pct": 20.0,
            "m5_buys": 2,
            "volume_m5_usd": 999_999,
            "liquidity_usd": 5_000,
            "market_cap_usd": 10_000,
        },
        {
            "symbol": "BUYS",
            "kols": 1,
            "smart_wallet_count": 0,
            "report_priority_score": 1,
            "m5_change_pct": 20.0,
            "m5_buys": 10,
            "volume_m5_usd": 1,
            "liquidity_usd": 5_000,
            "market_cap_usd": 10_000,
        },
    ]

    assert [row["symbol"] for row in sort_ignition_rows(rows)] == ["BUYS", "VOL"]
