from dexscreen.pool_universe import (
    SUSHISWAP_V2_FACTORY,
    UNISWAP_V2_FACTORY,
    UNISWAP_V3_FACTORY,
)


def test_factory_topics_are_0x_prefixed() -> None:
    for spec in (UNISWAP_V2_FACTORY, UNISWAP_V3_FACTORY, SUSHISWAP_V2_FACTORY):
        assert spec.created_topic.startswith("0x")
        assert spec.swap_topic.startswith("0x")
