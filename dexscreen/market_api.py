from __future__ import annotations

from typing import Any

import requests

from dexscreen.market import infer_normalized_total_supply
from dexscreen.models import LivePoolSnapshot


class MarketApiClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})

    def _snapshot_from_pair(self, pair: dict[str, Any]) -> LivePoolSnapshot:
        price_usd = float(pair["priceUsd"])
        market_cap = float(pair["marketCap"]) if pair.get("marketCap") is not None else None
        fdv = float(pair["fdv"]) if pair.get("fdv") is not None else None
        normalized_supply = infer_normalized_total_supply(
            price_usd=price_usd,
            market_cap_usd=market_cap,
            fdv_usd=fdv,
        )
        txns = pair.get("txns") or {}
        volumes = pair.get("volume") or {}
        changes = pair.get("priceChange") or {}
        return LivePoolSnapshot(
            chain=pair["chainId"],
            dex=pair["dexId"],
            pool_address=str(pair["pairAddress"]).lower(),
            token_address=str(pair["baseToken"]["address"]).lower(),
            symbol=str(pair["baseToken"]["symbol"]),
            token_name=str(pair["baseToken"]["name"]).strip(),
            quote_token_address=str(pair["quoteToken"]["address"]).lower(),
            pair_created_ts=int(pair.get("pairCreatedAt") or 0) // 1000,
            price_usd=price_usd,
            market_cap_usd=market_cap,
            fdv_usd=fdv,
            liquidity_usd=float((pair.get("liquidity") or {}).get("usd") or 0.0),
            volume_m5_usd=float(volumes.get("m5") or 0.0),
            volume_h1_usd=float(volumes.get("h1") or 0.0),
            price_change_m5_pct=float(changes.get("m5") or 0.0),
            price_change_h1_pct=float(changes.get("h1") or 0.0),
            tx_buys_m5=int((txns.get("m5") or {}).get("buys") or 0),
            tx_sells_m5=int((txns.get("m5") or {}).get("sells") or 0),
            normalized_total_supply=normalized_supply,
            raw=pair,
        )

    def fetch_dexscreener_pair(self, *, chain: str, pool_address: str) -> LivePoolSnapshot | None:
        response = self.session.get(
            f"https://api.dexscreener.com/latest/dex/pairs/{chain}/{pool_address}",
            timeout=30,
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        pair = payload.get("pair") or (payload.get("pairs") or [None])[0]
        if not pair:
            return None
        try:
            return self._snapshot_from_pair(pair)
        except (KeyError, TypeError, ValueError):
            return None

    def fetch_primary_pair_for_token(self, *, chain: str, token_address: str) -> LivePoolSnapshot | None:
        response = self.session.get(
            f"https://api.dexscreener.com/tokens/v1/{chain}/{token_address}",
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        pairs: list[dict[str, Any]] = payload if isinstance(payload, list) else list((payload.get("pairs") or []))
        if not pairs:
            return None
        pair = max(
            pairs,
            key=lambda item: (
                float((item.get("liquidity") or {}).get("usd") or 0.0),
                float((item.get("volume") or {}).get("m5") or 0.0),
            ),
        )
        try:
            return self._snapshot_from_pair(pair)
        except (KeyError, TypeError, ValueError):
            return None
