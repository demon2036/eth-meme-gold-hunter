from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from dexscreen.debot import enrich_rows_with_debot_kol, kol_priority_tuple


DEX_BASE = "https://dexscreener.com/ethereum"
DEX_PAIR_API = "https://api.dexscreener.com/latest/dex/pairs/ethereum/{pair}"
DEFAULT_OUTPUT = Path("dexscreen/output/eth_ignition_latest.json")


def build_embed_url(*, min_m5_change: float, min_m5_buys: int) -> str:
    params = {
        "rankBy": "priceChangeM5",
        "min5MBuys": str(min_m5_buys),
        "min5MChg": _compact_number(min_m5_change),
        "embed": "1",
    }
    return f"{DEX_BASE}?{urlencode(params)}"


def extract_ethereum_pair_addresses(html: str) -> list[str]:
    seen: set[str] = set()
    pairs: list[str] = []
    for match in re.finditer(r'href="/ethereum/(0x[a-fA-F0-9]{40,64})(?:[/?#][^"]*)?"', html):
        pair = match.group(1).lower()
        if pair in seen:
            continue
        seen.add(pair)
        pairs.append(pair)
    return pairs


def pair_passes_ignition_filter(
    pair: dict[str, Any],
    *,
    min_m5_change: float = 15.0,
    min_m5_buys: int = 2,
    min_market_cap: float = 10_000,
    min_liquidity: float = 5_000,
) -> bool:
    market_cap = _float(pair.get("marketCap") or pair.get("fdv"))
    return (
        _float((pair.get("priceChange") or {}).get("m5")) > min_m5_change
        and _int(((pair.get("txns") or {}).get("m5") or {}).get("buys")) >= min_m5_buys
        and market_cap >= min_market_cap
        and _float((pair.get("liquidity") or {}).get("usd")) >= min_liquidity
    )


def sort_ignition_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: kol_priority_tuple(row)
        + (
            -_float(row.get("m5_change_pct")),
            -_int(row.get("m5_buys")),
            -_float(row.get("liquidity_usd")),
            -_float(row.get("market_cap_usd")),
        ),
    )


def scan_eth_ignition(args: argparse.Namespace) -> dict[str, Any]:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0",
            "Accept": "text/html,application/json,*/*",
            "Referer": "https://dexscreener.com/ethereum",
        }
    )

    source_url = build_embed_url(min_m5_change=args.min_m5_change, min_m5_buys=args.min_m5_buys)
    page = session.get(source_url, timeout=args.timeout)
    page.raise_for_status()
    pair_addresses = extract_ethereum_pair_addresses(page.text)[: args.max_pairs]

    fetched: list[dict[str, Any]] = []
    matches: list[dict[str, Any]] = []
    warnings: list[str] = []
    for pair_address in pair_addresses:
        try:
            payload = _get_json(session, DEX_PAIR_API.format(pair=pair_address), args.timeout)
        except requests.RequestException as exc:
            warnings.append(f"pair_fetch_failed:{pair_address}:{exc}")
            continue
        pair = payload.get("pair") or (payload.get("pairs") or [None])[0]
        if not pair:
            continue
        row = _row_from_pair(pair)
        fetched.append(row)
        if pair_passes_ignition_filter(
            pair,
            min_m5_change=args.min_m5_change,
            min_m5_buys=args.min_m5_buys,
            min_market_cap=args.min_market_cap,
            min_liquidity=args.min_liquidity,
        ):
            row["report_eligible"] = True
            row["report_gate_source"] = "dex_ignition"
            row["report_gate"] = {
                "liquidity_usd_min": args.min_liquidity,
                "price_change_m5_gt": args.min_m5_change,
                "market_cap_usd_min": args.min_market_cap,
                "txns_m5_buys_min": args.min_m5_buys,
            }
            matches.append(row)

    matches = sort_ignition_rows(enrich_rows_with_debot_kol(matches, chain="eth", token_key="token"))

    return {
        "scanned_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_url": source_url,
        "thresholds": {
            "min_m5_change": args.min_m5_change,
            "min_m5_buys": args.min_m5_buys,
            "min_market_cap": args.min_market_cap,
            "min_liquidity": args.min_liquidity,
        },
        "source_pair_count": len(pair_addresses),
        "fetched_pair_count": len(fetched),
        "pair_fetch_error_count": len(warnings),
        "warnings": warnings,
        "match_count": len(matches),
        "matches": matches,
        "fetched": fetched if args.include_fetched else [],
    }


def main() -> None:
    args = parse_args()
    result = scan_eth_ignition(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print_summary(result, output=args.output)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan DexScreener ETH m5 ignition candidates.")
    parser.add_argument("--min-m5-change", type=float, default=15.0)
    parser.add_argument("--min-m5-buys", type=int, default=2)
    parser.add_argument("--min-market-cap", type=float, default=10_000)
    parser.add_argument("--min-liquidity", type=float, default=5_000)
    parser.add_argument("--max-pairs", type=int, default=100)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--include-fetched", action="store_true")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def print_summary(result: dict[str, Any], *, output: Path) -> None:
    print(f"scanned_at_utc: {result['scanned_at_utc']}")
    print(f"source_url: {result['source_url']}")
    print(f"source_pair_count: {result['source_pair_count']}")
    print(f"match_count: {result['match_count']}")
    print(f"output: {output}")
    if not result["matches"]:
        print("no matches")
        return

    for idx, row in enumerate(result["matches"], 1):
        print(
            f"{idx:02d}. {row['symbol']}/{row['quote_symbol']} "
            f"m5={row['m5_change_pct']:.2f}% "
            f"buys={row['m5_buys']} sells={row['m5_sells']} "
            f"vol5m=${row['volume_m5_usd']:,.0f} "
            f"mc=${row['market_cap_usd']:,.0f} "
            f"liq=${row['liquidity_usd']:,.0f} "
            f"kol_hold={int(row.get('kol_hold_count') or 0)} kols={int(row.get('kols') or 0)} "
            f"age={row['pair_age']} "
            f"{row['url']}"
        )


def _row_from_pair(pair: dict[str, Any]) -> dict[str, Any]:
    tx_m5 = ((pair.get("txns") or {}).get("m5") or {})
    volume = pair.get("volume") or {}
    changes = pair.get("priceChange") or {}
    liquidity = pair.get("liquidity") or {}
    pair_created_ms = _int(pair.get("pairCreatedAt"))
    market_cap = _float(pair.get("marketCap") or pair.get("fdv"))
    return {
        "chain": pair.get("chainId"),
        "dex": pair.get("dexId"),
        "pair": pair.get("pairAddress"),
        "token": (pair.get("baseToken") or {}).get("address"),
        "symbol": (pair.get("baseToken") or {}).get("symbol"),
        "name": (pair.get("baseToken") or {}).get("name"),
        "quote_symbol": (pair.get("quoteToken") or {}).get("symbol"),
        "price_usd": _float(pair.get("priceUsd")),
        "market_cap_usd": market_cap,
        "liquidity_usd": _float(liquidity.get("usd")),
        "volume_m5_usd": _float(volume.get("m5")),
        "volume_h1_usd": _float(volume.get("h1")),
        "m5_change_pct": _float(changes.get("m5")),
        "h1_change_pct": _float(changes.get("h1")),
        "h6_change_pct": _float(changes.get("h6")),
        "m5_buys": _int(tx_m5.get("buys")),
        "m5_sells": _int(tx_m5.get("sells")),
        "pair_created_at": datetime.fromtimestamp(pair_created_ms / 1000, UTC).isoformat(timespec="seconds")
        if pair_created_ms
        else None,
        "pair_age": _age(pair_created_ms),
        "url": pair.get("url"),
    }


def _get_json(session: requests.Session, url: str, timeout: float) -> dict[str, Any]:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def _age(pair_created_ms: int) -> str:
    if not pair_created_ms:
        return "-"
    seconds = max(0, int(datetime.now(UTC).timestamp() - pair_created_ms / 1000))
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86_400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86_400}d"


def _float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _compact_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


if __name__ == "__main__":
    main()
