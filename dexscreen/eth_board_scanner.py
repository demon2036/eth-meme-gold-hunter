from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

import requests


TIMEFRAME_TO_RANKBY = {
    "m5": "priceChangeM5",
    "h1": "priceChangeH1",
    "h6": "priceChangeH6",
}

TIMEFRAME_TO_CHANGE_KEY = {
    "m5": "m5",
    "h1": "h1",
    "h6": "h6",
}

BASE_URL = "https://dexscreener.com/ethereum"


@dataclass(slots=True)
class BoardRow:
    scanned_at_ts: int
    timeframe: str
    board_rank: int
    pair_address: str
    token_address: str
    symbol: str
    token_name: str
    price_change_pct: float
    market_cap_usd: float | None
    fdv_usd: float | None
    liquidity_usd: float | None
    price_usd: float | None
    raw_json: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "scanned_at_ts": self.scanned_at_ts,
            "timeframe": self.timeframe,
            "board_rank": self.board_rank,
            "pair_address": self.pair_address,
            "token_address": self.token_address,
            "symbol": self.symbol,
            "token_name": self.token_name,
            "price_change_pct": self.price_change_pct,
            "market_cap_usd": self.market_cap_usd,
            "fdv_usd": self.fdv_usd,
            "liquidity_usd": self.liquidity_usd,
            "price_usd": self.price_usd,
            "raw_json": dict(self.raw_json),
        }


def build_rank_url(timeframe: str) -> str:
    rank_by = TIMEFRAME_TO_RANKBY[_normalize_timeframe(timeframe)]
    return f"{BASE_URL}?rankBy={rank_by}&embed=1"


def extract_server_data_blob(html: str) -> str:
    marker = "window.__SERVER_DATA = "
    start = html.find(marker)
    if start < 0:
        raise ValueError("window.__SERVER_DATA not found")
    start += len(marker)
    end = html.find("</script>", start)
    if end < 0:
        raise ValueError("window.__SERVER_DATA closing </script> not found")
    return html[start:end].strip().rstrip(";")


def load_server_data(blob: str) -> dict[str, Any]:
    normalized = str(blob)
    normalized = re.sub(r'new URL\("([^"]*)"\)', r'"\1"', normalized)
    normalized = re.sub(r'new Date\("([^"]*)"\)', r'"\1"', normalized)
    normalized = normalized.replace(":undefined", ":null")
    normalized = normalized.replace(",undefined", ",null")
    normalized = normalized.replace("[undefined", "[null")
    normalized = normalized.replace("undefined]", "null]")
    normalized = normalized.replace(":NaN", ":null")
    normalized = normalized.replace(":Infinity", ":null")
    normalized = normalized.replace(":-Infinity", ":null")
    return json.loads(normalized)


def positive_board_rows_from_html(html: str, *, timeframe: str, scanned_at_ts: int) -> list[BoardRow]:
    payload = load_server_data(extract_server_data_blob(html))
    pairs = _pairs_from_payload(payload)
    rows: list[BoardRow] = []
    timeframe = _normalize_timeframe(timeframe)
    for board_rank, pair in enumerate(pairs, start=1):
        row = _board_row_from_pair(pair, timeframe=timeframe, scanned_at_ts=int(scanned_at_ts), board_rank=board_rank)
        if row.price_change_pct > 3.0:
            rows.append(row)
    return rows


def fetch_positive_board_rows(
    *,
    timeframe: str,
    scanned_at_ts: int | None = None,
    session: requests.Session | None = None,
    timeout: float = 30.0,
) -> list[BoardRow]:
    timeframe = _normalize_timeframe(timeframe)
    scanned_at_ts = int(scanned_at_ts or time.time())
    own_session = session is None
    session = session or requests.Session()
    if own_session:
        session.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "text/html,*/*"})
    response = session.get(build_rank_url(timeframe), timeout=timeout)
    response.raise_for_status()
    return positive_board_rows_from_html(response.text, timeframe=timeframe, scanned_at_ts=scanned_at_ts)


def _normalize_timeframe(timeframe: str) -> str:
    normalized = str(timeframe or "").strip().lower()
    if normalized not in TIMEFRAME_TO_RANKBY:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    return normalized


def _pairs_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    route = payload.get("route") if isinstance(payload, dict) else None
    data = route.get("data") if isinstance(route, dict) else None
    dex_data = data.get("dexScreenerData") if isinstance(data, dict) else None
    pairs = dex_data.get("pairs") if isinstance(dex_data, dict) else None
    return list(pairs) if isinstance(pairs, list) else []


def _board_row_from_pair(pair: dict[str, Any], *, timeframe: str, scanned_at_ts: int, board_rank: int) -> BoardRow:
    base_token = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
    price_change = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
    liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
    return BoardRow(
        scanned_at_ts=int(scanned_at_ts),
        timeframe=timeframe,
        board_rank=int(board_rank),
        pair_address=str(pair.get("pairAddress") or "").lower(),
        token_address=str(base_token.get("address") or "").lower(),
        symbol=str(base_token.get("symbol") or ""),
        token_name=str(base_token.get("name") or "").strip(),
        price_change_pct=_float(price_change.get(TIMEFRAME_TO_CHANGE_KEY[timeframe])),
        market_cap_usd=_optional_float(pair.get("marketCap")),
        fdv_usd=_optional_float(pair.get("fdv")),
        liquidity_usd=_optional_float(liquidity.get("usd")),
        price_usd=_optional_float(pair.get("priceUsd")),
        raw_json=dict(pair),
    )


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _float(value: Any) -> float:
    result = _optional_float(value)
    return float(result or 0.0)
