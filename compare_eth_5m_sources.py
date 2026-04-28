#!/usr/bin/env python3
"""
Compare ETH 5-minute movers across GMGN, DexScreener, and optionally GeckoTerminal.

Why this exists:
- GMGN can rank ETH movers on a 5m basis via the official CLI.
- DexScreener exposes public pair-level 5m deltas.
- GeckoTerminal exposes public pool-level 5m deltas / OHLC, but with stricter rate limits.

Important:
- These sources do NOT necessarily use identical definitions for "5m".
- Treat DexScreener as a comparison baseline, not ground truth.
- Large differences can be caused by rolling-window vs candle math, token-vs-pair aggregation,
  indexing lag, or trade filtering.

Usage examples:
  python compare_eth_5m_sources.py
  python compare_eth_5m_sources.py --limit 30
  python compare_eth_5m_sources.py --include-gecko 5
  GMGN_API_KEY=... python compare_eth_5m_sources.py
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests


GMGN_DEMO_KEY = "gmgn_solbscbaseethmonadtron"
DEX_TOKEN_URL = "https://api.dexscreener.com/tokens/v1/ethereum/{address}"
DEX_PAIR_URL = "https://api.dexscreener.com/latest/dex/pairs/ethereum/{pair}"
GECKO_POOL_URL = "https://api.geckoterminal.com/api/v2/networks/eth/pools/{pair}"


@dataclass
class ComparisonRow:
    symbol: str
    address: str
    pair: str
    pair_count: int
    gmgn_m5: float
    gmgn_volume: float
    gmgn_swaps: int
    dex_m5: float
    dex_volume: float
    dex_swaps: int
    liquidity_usd: float

    @property
    def abs_diff(self) -> float:
        return abs(self.gmgn_m5 - self.dex_m5)

    @property
    def signed_diff(self) -> float:
        return self.gmgn_m5 - self.dex_m5


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare ETH 5m movers across GMGN and DexScreener, with optional GeckoTerminal spot checks."
    )
    parser.add_argument("--limit", type=int, default=20, help="How many GMGN trending tokens to inspect.")
    parser.add_argument(
        "--include-gecko",
        type=int,
        default=0,
        help="Spot-check this many rows against GeckoTerminal pair m5 data. Keep small to avoid rate limits.",
    )
    parser.add_argument(
        "--min-gmgn-swaps",
        type=int,
        default=0,
        help="Skip GMGN rows below this 5m swaps threshold before comparing.",
    )
    parser.add_argument(
        "--min-dex-swaps",
        type=int,
        default=0,
        help="Skip Dex rows below this 5m swaps threshold after pair selection.",
    )
    parser.add_argument(
        "--sleep-between-gecko",
        type=float,
        default=4.0,
        help="Seconds to sleep between GeckoTerminal spot checks.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="HTTP timeout in seconds.",
    )
    return parser.parse_args()


def gmgn_api_key() -> str:
    return os.environ.get("GMGN_API_KEY", GMGN_DEMO_KEY)


def run_gmgn_trending(limit: int) -> List[Dict[str, Any]]:
    env = os.environ.copy()
    env["GMGN_API_KEY"] = gmgn_api_key()
    cmd = [
        "npx",
        "-y",
        "gmgn-cli",
        "market",
        "trending",
        "--chain",
        "eth",
        "--interval",
        "5m",
        "--limit",
        str(limit),
        "--raw",
    ]
    out = subprocess.check_output(cmd, env=env, text=True)
    payload = json.loads(out)
    return payload["data"]["rank"]


def get_json(session: requests.Session, url: str, timeout: float) -> Any:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def choose_dex_pair(pairs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not pairs:
        return None
    # Favor liquidity first so we compare against the dominant pair the market is most likely watching.
    # Break ties with m5 volume.
    return max(
        pairs,
        key=lambda p: (
            float((p.get("liquidity") or {}).get("usd") or 0),
            float((p.get("volume") or {}).get("m5") or 0),
        ),
    )


def fetch_dex_pairs(addresses: Iterable[str], timeout: float) -> Dict[str, List[Dict[str, Any]]]:
    session = requests.Session()

    def one(address: str) -> Tuple[str, List[Dict[str, Any]]]:
        data = get_json(session, DEX_TOKEN_URL.format(address=address), timeout)
        return address.lower(), data

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        return dict(pool.map(one, addresses))


def build_rows(gmgn_rows: List[Dict[str, Any]], dex_map: Dict[str, List[Dict[str, Any]]], args: argparse.Namespace) -> List[ComparisonRow]:
    rows: List[ComparisonRow] = []
    for token in gmgn_rows:
        if int(token.get("swaps") or 0) < args.min_gmgn_swaps:
            continue

        pairs = dex_map.get(token["address"].lower()) or []
        dex_pair = choose_dex_pair(pairs)
        if not dex_pair:
            continue

        dex_txns = (dex_pair.get("txns") or {}).get("m5") or {}
        dex_swaps = int(dex_txns.get("buys", 0) or 0) + int(dex_txns.get("sells", 0) or 0)
        if dex_swaps < args.min_dex_swaps:
            continue

        dex_m5 = (dex_pair.get("priceChange") or {}).get("m5")
        if dex_m5 is None:
            continue

        rows.append(
            ComparisonRow(
                symbol=str(token.get("symbol") or ""),
                address=str(token["address"]),
                pair=str(dex_pair["pairAddress"]),
                pair_count=len(pairs),
                gmgn_m5=float(token["price_change_percent5m"]),
                gmgn_volume=float(token.get("volume") or 0),
                gmgn_swaps=int(token.get("swaps") or 0),
                dex_m5=float(dex_m5),
                dex_volume=float((dex_pair.get("volume") or {}).get("m5") or 0),
                dex_swaps=dex_swaps,
                liquidity_usd=float((dex_pair.get("liquidity") or {}).get("usd") or 0),
            )
        )
    return rows


def gecko_spot_check(rows: List[ComparisonRow], count: int, timeout: float, delay: float) -> List[Dict[str, Any]]:
    if count <= 0:
        return []

    session = requests.Session()
    results: List[Dict[str, Any]] = []
    for row in rows[:count]:
        url = GECKO_POOL_URL.format(pair=row.pair)
        try:
            response = session.get(url, timeout=timeout)
            item: Dict[str, Any] = {
                "symbol": row.symbol,
                "pair": row.pair,
                "status": response.status_code,
            }
            if response.status_code == 200:
                attrs = response.json()["data"]["attributes"]
                tx = attrs.get("transactions") or {}
                m5_tx = tx.get("m5") or {}
                item.update(
                    {
                        "gecko_m5": float((attrs.get("price_change_percentage") or {}).get("m5") or 0),
                        "gecko_volume": float((attrs.get("volume_usd") or {}).get("m5") or 0),
                        "gecko_swaps": int(m5_tx.get("buys", 0) or 0) + int(m5_tx.get("sells", 0) or 0),
                    }
                )
            else:
                item["error"] = response.text[:200].replace("\n", " ")
            results.append(item)
        except Exception as exc:  # pragma: no cover - operational reporting path
            results.append({"symbol": row.symbol, "pair": row.pair, "status": "error", "error": str(exc)})
        time.sleep(delay)
    return results


def format_pp(value: float) -> str:
    return f"{value:>8.3f}"


def print_summary(rows: List[ComparisonRow]) -> None:
    if not rows:
        print("No comparable rows found.")
        return

    abs_diffs = [r.abs_diff for r in rows]
    print(f"Compared rows: {len(rows)}")
    print(f"Median abs diff (GMGN vs Dex m5, percentage points): {statistics.median(abs_diffs):.3f}")
    print(f"Mean abs diff   (GMGN vs Dex m5, percentage points): {statistics.mean(abs_diffs):.3f}")
    print(f"Max abs diff    (GMGN vs Dex m5, percentage points): {max(abs_diffs):.3f}")
    print()

    def emit(title: str, chosen: List[ComparisonRow]) -> None:
        print(title)
        print(
            "symbol        gmgn_m5   dex_m5    diff   gm_vol   dex_vol  gm_swaps dex_swaps   liq_usd   pair"
        )
        for row in chosen:
            print(
                f"{row.symbol[:12]:<12}"
                f"{format_pp(row.gmgn_m5)}"
                f"{format_pp(row.dex_m5)}"
                f"{format_pp(row.signed_diff)}"
                f"{row.gmgn_volume:>9.1f}"
                f"{row.dex_volume:>10.1f}"
                f"{row.gmgn_swaps:>10}"
                f"{row.dex_swaps:>10}"
                f"{row.liquidity_usd:>10.1f}   "
                f"{row.pair}"
            )
        print()

    emit("Closest rows", sorted(rows, key=lambda r: r.abs_diff)[:10])
    emit("Farthest rows", sorted(rows, key=lambda r: r.abs_diff, reverse=True)[:10])


def print_gecko(results: List[Dict[str, Any]], rows_by_pair: Dict[str, ComparisonRow]) -> None:
    if not results:
        return
    print("GeckoTerminal spot checks")
    print("symbol        gmgn_m5   dex_m5  gecko_m5   gm_vol   dex_vol gecko_vol  statuses")
    for item in results:
        row = rows_by_pair[item["pair"]]
        if item.get("status") == 200:
            print(
                f"{row.symbol[:12]:<12}"
                f"{format_pp(row.gmgn_m5)}"
                f"{format_pp(row.dex_m5)}"
                f"{format_pp(float(item['gecko_m5']))}"
                f"{row.gmgn_volume:>9.1f}"
                f"{row.dex_volume:>10.1f}"
                f"{float(item['gecko_volume']):>10.1f}   "
                f"ok"
            )
        else:
            print(
                f"{row.symbol[:12]:<12}"
                f"{format_pp(row.gmgn_m5)}"
                f"{format_pp(row.dex_m5)}"
                f"{'n/a':>8}"
                f"{row.gmgn_volume:>9.1f}"
                f"{row.dex_volume:>10.1f}"
                f"{'n/a':>10}   "
                f"{item.get('status')}: {item.get('error','')[:60]}"
            )
    print()


def main() -> int:
    args = parse_args()
    try:
        gmgn_rows = run_gmgn_trending(args.limit)
    except subprocess.CalledProcessError as exc:
        print("Failed to run gmgn-cli.", file=sys.stderr)
        print(exc, file=sys.stderr)
        return 1

    dex_map = fetch_dex_pairs([row["address"] for row in gmgn_rows], args.timeout)
    rows = build_rows(gmgn_rows, dex_map, args)
    print_summary(rows)

    if args.include_gecko > 0 and rows:
        gecko_results = gecko_spot_check(
            sorted(rows, key=lambda r: r.abs_diff, reverse=True),
            args.include_gecko,
            timeout=args.timeout,
            delay=args.sleep_between_gecko,
        )
        print_gecko(gecko_results, {row.pair: row for row in rows})

    print("Notes:")
    print("- DexScreener is used here as a comparison baseline, not a mathematical ground truth.")
    print("- A large m5 difference does not automatically mean one side is wrong.")
    print("- Common causes: rolling 5m vs completed 5m candle, pair-vs-token aggregation,")
    print("  trade filtering, indexing lag, and extremely fast-moving low-liquidity pools.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
