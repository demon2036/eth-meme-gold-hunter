from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from web3 import Web3
from web3._utils.events import get_event_data

from dexscreen.rpc import EthereumRpcClient
from dexscreen.store import DexscreenStore


PAIR_CREATED_ABI = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "internalType": "address", "name": "token0", "type": "address"},
        {"indexed": True, "internalType": "address", "name": "token1", "type": "address"},
        {"indexed": False, "internalType": "address", "name": "pair", "type": "address"},
        {"indexed": False, "internalType": "uint256", "name": "", "type": "uint256"},
    ],
    "name": "PairCreated",
    "type": "event",
}

POOL_CREATED_ABI = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "internalType": "address", "name": "token0", "type": "address"},
        {"indexed": True, "internalType": "address", "name": "token1", "type": "address"},
        {"indexed": True, "internalType": "uint24", "name": "fee", "type": "uint24"},
        {"indexed": False, "internalType": "int24", "name": "tickSpacing", "type": "int24"},
        {"indexed": False, "internalType": "address", "name": "pool", "type": "address"},
    ],
    "name": "PoolCreated",
    "type": "event",
}


@dataclass(slots=True)
class FactorySpec:
    name: str
    dex: str
    version: str
    chain: str
    factory_address: str
    created_event_abi: dict[str, Any]
    created_topic: str
    start_block: int
    swap_topic: str


def _topic_hash(signature: str) -> str:
    return Web3.to_hex(Web3.keccak(text=signature))


UNISWAP_V2_FACTORY = FactorySpec(
    name="uniswap_v2",
    dex="uniswap",
    version="v2",
    chain="ethereum",
    factory_address="0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f",
    created_event_abi=PAIR_CREATED_ABI,
    created_topic=_topic_hash("PairCreated(address,address,address,uint256)"),
    start_block=10_000_835,
    swap_topic=_topic_hash("Swap(address,uint256,uint256,uint256,uint256,address)"),
)

UNISWAP_V3_FACTORY = FactorySpec(
    name="uniswap_v3",
    dex="uniswap",
    version="v3",
    chain="ethereum",
    factory_address="0x1F98431c8aD98523631AE4a59f267346ea31F984",
    created_event_abi=POOL_CREATED_ABI,
    created_topic=_topic_hash("PoolCreated(address,address,uint24,int24,address)"),
    start_block=12_369_621,
    swap_topic=_topic_hash("Swap(address,address,int256,int256,uint160,uint128,int24)"),
)

SUSHISWAP_V2_FACTORY = FactorySpec(
    name="sushiswap_v2",
    dex="sushiswap",
    version="v2",
    chain="ethereum",
    factory_address="0xC0AEe478e3658e2610c5F7A4A2E1777cE9e4f2Ac",
    created_event_abi=PAIR_CREATED_ABI,
    created_topic=_topic_hash("PairCreated(address,address,address,uint256)"),
    start_block=10_794_229,
    swap_topic=_topic_hash("Swap(address,uint256,uint256,uint256,uint256,address)"),
)


def enabled_factories(*, enable_uniswap_v2: bool, enable_uniswap_v3: bool, enable_sushiswap_v2: bool) -> list[FactorySpec]:
    specs: list[FactorySpec] = []
    if enable_uniswap_v2:
        specs.append(UNISWAP_V2_FACTORY)
    if enable_uniswap_v3:
        specs.append(UNISWAP_V3_FACTORY)
    if enable_sushiswap_v2:
        specs.append(SUSHISWAP_V2_FACTORY)
    return specs


def backfill_factory(
    *,
    rpc: EthereumRpcClient,
    store: DexscreenStore,
    spec: FactorySpec,
    chunk_size: int = 2_000,
    end_block: int | None = None,
) -> int:
    latest_block = int(end_block or rpc.block_number())
    state_key = f"factory_backfill:{spec.name}"
    last_done = int(store.get_state(state_key) or (spec.start_block - 1))
    event_abi = spec.created_event_abi
    inserted = 0

    while last_done < latest_block:
        to_block = min(last_done + chunk_size, latest_block)
        logs = rpc.get_logs(
            from_block=last_done + 1,
            to_block=to_block,
            address=spec.factory_address,
            topics=[spec.created_topic],
        )
        rows: list[dict[str, Any]] = []
        for log in logs:
            decoded = get_event_data(rpc.w3.codec, event_abi, log)
            args = decoded["args"]
            pool_address = args.get("pair") or args.get("pool")
            rows.append(
                {
                    "chain": spec.chain,
                    "dex": spec.dex,
                    "version": spec.version,
                    "pool_address": str(pool_address),
                    "token0": str(args["token0"]),
                    "token1": str(args["token1"]),
                    "created_block": int(log["blockNumber"]),
                    "created_ts": 0,
                    "raw": {"logIndex": int(log["logIndex"])},
                }
            )
        if rows:
            store.upsert_pools(rows)
            inserted += len(rows)
        store.set_state(state_key, str(to_block))
        last_done = to_block
    return inserted
