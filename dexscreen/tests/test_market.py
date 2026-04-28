from dexscreen.market import calculate_market_cap, mc_alignment
from dexscreen.market_api import MarketApiClient


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload




def test_calculate_market_cap_matches_michael_dex_snapshot() -> None:
    price_usd = 0.001362
    normalized_total_supply = 1_000_000_000
    assert calculate_market_cap(price_usd, normalized_total_supply) == 1_362_000.0


def test_mc_alignment_for_michael_is_rounding_close() -> None:
    alignment = mc_alignment(
        price_usd=0.001362,
        normalized_total_supply=1_000_000_000,
        reference_market_cap=1_362_038.0,
    )
    assert alignment.calculated_market_cap == 1_362_000.0
    assert alignment.absolute_diff == 38.0
    assert alignment.percent_diff < 0.01


def test_fetch_dexscreener_pair_returns_none_when_required_price_field_missing() -> None:
    client = MarketApiClient()

    class FakeSession:
        def get(self, url: str, timeout: float = 0):
            return _FakeResponse({
                "pair": {
                    "chainId": "ethereum",
                    "dexId": "uniswap",
                    "pairAddress": "0xpool",
                    "baseToken": {"address": "0xtoken", "symbol": "AAA", "name": "Alpha"},
                    "quoteToken": {"address": "0xweth", "symbol": "WETH"},
                }
            })

    client.session = FakeSession()

    assert client.fetch_dexscreener_pair(chain="ethereum", pool_address="0xpool") is None
