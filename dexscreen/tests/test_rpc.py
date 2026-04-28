from dexscreen.rpc import EthereumRpcClient


def test_rpc_client_initializes_web3_provider() -> None:
    client = EthereumRpcClient("https://cloudflare-eth.com")

    assert client.w3 is not None
