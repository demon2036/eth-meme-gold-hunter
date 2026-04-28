from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests
from web3 import Web3


@dataclass(slots=True)
class EthereumRpcClient:
    rpc_url: str
    _session: requests.Session = field(init=False, repr=False)
    w3: Web3 = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._session = requests.Session()
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url, request_kwargs={"timeout": 30}))

    def block_number(self) -> int:
        return int(self.w3.eth.block_number)

    def get_logs(self, *, from_block: int, to_block: int, address: str | None = None, topics: list[str | None] | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"fromBlock": int(from_block), "toBlock": int(to_block)}
        if address:
            params["address"] = Web3.to_checksum_address(address)
        if topics:
            params["topics"] = topics
        return [dict(log) for log in self.w3.eth.get_logs(params)]
