from __future__ import annotations

import argparse
import html
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

from dexscreen.debot import enrich_rows_with_debot_kol, kol_priority_tuple


PROFILE_URL = "https://api.dexscreener.com/token-profiles/latest/v1"
BOOST_URL = "https://api.dexscreener.com/token-boosts/latest/v1"
ORDERS_URL = "https://api.dexscreener.com/orders/v1/{chain}/{token}"
TOKEN_PAIRS_URL = "https://api.dexscreener.com/token-pairs/v1/{chain}/{token}"
DEFAULT_JSON = Path("dexscreen/output/eth_promo_latest.json")
DEFAULT_HTML = Path("dexscreen/output/eth_promo_latest.html")


PROMO_ORDER_TYPES = {"tokenProfile", "tokenAd", "communityTakeover"}


def latest_event_for_token(
    *,
    token_address: str,
    profile_updated_at: str | None,
    orders_payload: dict[str, Any],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    for order in orders_payload.get("orders") or []:
        event_type = str(order.get("type") or "")
        if event_type not in PROMO_ORDER_TYPES:
            continue
        ts = _int(order.get("paymentTimestamp"))
        if ts <= 0:
            continue
        events.append(
            {
                "event_type": event_type,
                "status": order.get("status"),
                "event_ts_ms": ts,
                "event_time": _iso_ms(ts),
                "amount": None,
                "source": "orders",
                "raw": order,
            }
        )

    for boost in orders_payload.get("boosts") or []:
        ts = _int(boost.get("paymentTimestamp"))
        if ts <= 0:
            continue
        events.append(
            {
                "event_type": "boost",
                "status": "paid",
                "event_ts_ms": ts,
                "event_time": _iso_ms(ts),
                "amount": _int(boost.get("amount")),
                "source": "orders.boosts",
                "raw": boost,
            }
        )

    profile_ts = _parse_iso_ms(profile_updated_at)
    if profile_ts > 0:
        events.append(
            {
                "event_type": "profileUpdate",
                "status": "updated",
                "event_ts_ms": profile_ts,
                "event_time": _iso_ms(profile_ts),
                "amount": None,
                "source": "token-profiles/latest",
                "raw": {"tokenAddress": token_address, "updatedAt": profile_updated_at},
            }
        )

    return sorted(events, key=lambda event: _int(event.get("event_ts_ms")), reverse=True)


def merge_events_by_token(
    profile_items: list[dict[str, Any]],
    boost_items: list[dict[str, Any]],
    orders_by_token: dict[str, dict[str, Any]],
    *,
    chain: str = "ethereum",
) -> list[dict[str, Any]]:
    profiles: dict[str, dict[str, Any]] = {}
    boost_seen: dict[str, dict[str, Any]] = {}

    for item in profile_items:
        if item.get("chainId") != chain:
            continue
        token = _token(item)
        if token:
            profiles[token] = item

    for item in boost_items:
        if item.get("chainId") != chain:
            continue
        token = _token(item)
        if token and token not in boost_seen:
            boost_seen[token] = item

    rows: list[dict[str, Any]] = []
    for token in sorted(set(profiles) | set(boost_seen)):
        profile_item = profiles.get(token) or {}
        events = latest_event_for_token(
            token_address=token,
            profile_updated_at=profile_item.get("updatedAt"),
            orders_payload=orders_by_token.get(token) or {},
        )
        if not events and token in boost_seen:
            events = [
                {
                    "event_type": "boost",
                    "status": "latest-rank-only",
                    "event_ts_ms": 0,
                    "event_time": None,
                    "amount": _int(boost_seen[token].get("amount")),
                    "source": "token-boosts/latest",
                    "raw": boost_seen[token],
                }
            ]
        if not events:
            continue
        rows.append(
            {
                "chain": chain,
                "token_address": token,
                "profile": profile_item,
                "boost": boost_seen.get(token) or {},
                "latest_event": events[0],
                "events": events,
            }
        )
    return sort_promo_rows(rows)


def sort_promo_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: kol_priority_tuple(row) + (-_int((row.get("latest_event") or {}).get("event_ts_ms")),),
    )


def scan_eth_promos(args: argparse.Namespace) -> dict[str, Any]:
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})

    profiles = _get_json(session, PROFILE_URL, args.timeout)
    boosts = _get_json(session, BOOST_URL, args.timeout)
    source_tokens = _source_tokens_from_sources(profiles, boosts, args.chain)
    tokens = list(source_tokens)[: args.max_tokens]

    orders_by_token: dict[str, dict[str, Any]] = {}
    pairs_by_token: dict[str, list[dict[str, Any]]] = {}
    for token in tokens:
        source_token = source_tokens[token]
        orders_by_token[token] = _get_json(session, ORDERS_URL.format(chain=args.chain, token=source_token), args.timeout)
        pairs_by_token[token] = _get_json(session, TOKEN_PAIRS_URL.format(chain=args.chain, token=source_token), args.timeout)

    rows = merge_events_by_token(profiles, boosts, orders_by_token, chain=args.chain)
    enriched = [
        _enrich_row(row, pairs_by_token.get(row["token_address"]) or [])
        for row in rows
    ]
    enriched = enrich_rows_with_debot_kol(enriched, chain="eth", token_key="token_address")
    filtered = sort_promo_rows([
        row
        for row in enriched
        if _pair_passes(row, min_liquidity=args.min_liquidity, max_market_cap=args.max_market_cap)
    ])[: args.limit]

    return {
        "scanned_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "chain": args.chain,
        "thresholds": {
            "max_market_cap": args.max_market_cap,
            "min_liquidity": args.min_liquidity,
            "max_tokens": args.max_tokens,
        },
        "source_profile_count": len([item for item in profiles if item.get("chainId") == args.chain]),
        "source_boost_count": len([item for item in boosts if item.get("chainId") == args.chain]),
        "token_count": len(tokens),
        "match_count": len(filtered),
        "matches": filtered,
    }


def main() -> None:
    args = parse_args()
    result = scan_eth_promos(args)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    args.output_html.write_text(render_html(result), encoding="utf-8")
    print_summary(result, json_path=args.output_json, html_path=args.output_html)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="List latest ETH DexScreener profile/ad/boost meme promos.")
    parser.add_argument("--chain", default="ethereum")
    parser.add_argument("--max-market-cap", type=float, default=500_000)
    parser.add_argument("--min-liquidity", type=float, default=0)
    parser.add_argument("--max-tokens", type=int, default=120)
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--output-html", type=Path, default=DEFAULT_HTML)
    return parser.parse_args()


def print_summary(result: dict[str, Any], *, json_path: Path, html_path: Path) -> None:
    print(f"scanned_at_utc: {result['scanned_at_utc']}")
    print(f"profile_source_eth: {result['source_profile_count']}")
    print(f"boost_source_eth: {result['source_boost_count']}")
    print(f"match_count: {result['match_count']}")
    print(f"json: {json_path}")
    print(f"html: {html_path}")
    for idx, row in enumerate(result["matches"], 1):
        event = row["latest_event"]
        print(
            f"{idx:02d}. {row.get('symbol') or '?'} "
            f"{event['event_type']} {event.get('event_time') or 'rank-only'} "
            f"mc=${_float(row.get('market_cap_usd')):,.0f} "
            f"liq=${_float(row.get('liquidity_usd')):,.0f} "
            f"boost={row.get('boost_amount') or 0} "
            f"kol_hold={int(row.get('kol_hold_count') or 0)} kols={int(row.get('kols') or 0)} "
            f"{row.get('url') or ''}"
        )


def render_html(result: dict[str, Any]) -> str:
    rows = "\n".join(_render_row(row, idx) for idx, row in enumerate(result["matches"], 1))
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>ETH Dex Promo Monitor</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 24px; background: #0b0f14; color: #e6edf3; }}
    a {{ color: #7cc7ff; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
    th, td {{ border-bottom: 1px solid #26313d; padding: 8px; text-align: left; vertical-align: top; }}
    th {{ color: #9fb2c3; position: sticky; top: 0; background: #0b0f14; }}
    .event {{ font-weight: 700; color: #ffd166; }}
    .muted {{ color: #7d8b99; }}
  </style>
</head>
<body>
  <h1>ETH DexScreener Promo Monitor</h1>
  <p class="muted">Scanned at {html.escape(result['scanned_at_utc'])}. Sorted with active KOL holders first, then latest profile/ad/boost event descending.</p>
  <table>
    <thead>
      <tr><th>#</th><th>Token</th><th>Latest promo</th><th>MC / Liq</th><th>m5 / h1</th><th>Boost</th><th>KOL</th><th>Description</th></tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
</body>
</html>
"""


def _render_row(row: dict[str, Any], idx: int) -> str:
    event = row["latest_event"]
    url = row.get("url") or row.get("profile", {}).get("url") or "#"
    desc = (row.get("description") or row.get("profile", {}).get("description") or "")[:220]
    return f"""
<tr>
  <td>{idx}</td>
  <td><a href="{html.escape(url)}">{html.escape(str(row.get('symbol') or '?'))}</a><br><span class="muted">{html.escape(row['token_address'])}</span></td>
  <td><span class="event">{html.escape(str(event.get('event_type')))}</span><br>{html.escape(str(event.get('event_time') or 'rank-only'))}<br><span class="muted">{html.escape(str(event.get('status') or ''))}</span></td>
  <td>${_float(row.get('market_cap_usd')):,.0f}<br><span class="muted">${_float(row.get('liquidity_usd')):,.0f}</span></td>
  <td>{_float(row.get('m5_change_pct')):.2f}%<br><span class="muted">{_float(row.get('h1_change_pct')):.2f}%</span></td>
  <td>{_int(row.get('boost_amount'))} / total {_int(row.get('boost_total_amount'))}</td>
  <td>{"持有 " + str(_int(row.get('kol_hold_count'))) + " / 总数 " + str(_int(row.get('kols')))}</td>
  <td>{html.escape(desc)}</td>
</tr>"""


def _enrich_row(row: dict[str, Any], pairs: list[dict[str, Any]]) -> dict[str, Any]:
    pair = _choose_pair(pairs)
    profile = row.get("profile") or {}
    boost = row.get("boost") or {}
    enriched = dict(row)
    enriched.update(
        {
            "symbol": ((pair or {}).get("baseToken") or {}).get("symbol"),
            "name": ((pair or {}).get("baseToken") or {}).get("name"),
            "pair": (pair or {}).get("pairAddress"),
            "url": (pair or {}).get("url") or profile.get("url") or boost.get("url"),
            "description": profile.get("description") or boost.get("description"),
            "market_cap_usd": _float((pair or {}).get("marketCap") or (pair or {}).get("fdv")),
            "liquidity_usd": _float(((pair or {}).get("liquidity") or {}).get("usd")),
            "volume_m5_usd": _float(((pair or {}).get("volume") or {}).get("m5")),
            "m5_change_pct": _float(((pair or {}).get("priceChange") or {}).get("m5")),
            "h1_change_pct": _float(((pair or {}).get("priceChange") or {}).get("h1")),
            "h6_change_pct": _float(((pair or {}).get("priceChange") or {}).get("h6")),
            "boost_amount": _int(boost.get("amount")),
            "boost_total_amount": _int(boost.get("totalAmount")),
        }
    )
    return enriched


def _choose_pair(pairs: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not pairs:
        return None
    return max(
        pairs,
        key=lambda pair: (
            _float((pair.get("liquidity") or {}).get("usd")),
            _float((pair.get("volume") or {}).get("m5")),
        ),
    )


def _pair_passes(row: dict[str, Any], *, min_liquidity: float, max_market_cap: float) -> bool:
    market_cap = _float(row.get("market_cap_usd"))
    return market_cap > 0 and market_cap <= max_market_cap and _float(row.get("liquidity_usd")) >= min_liquidity


def _source_tokens_from_sources(profiles: list[dict[str, Any]], boosts: list[dict[str, Any]], chain: str) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for item in profiles + boosts:
        if item.get("chainId") != chain:
            continue
        source_token = str(item.get("tokenAddress") or "")
        token = source_token.lower()
        if token and token not in tokens:
            tokens[token] = source_token
    return tokens


def _token(item: dict[str, Any]) -> str:
    return str(item.get("tokenAddress") or "").lower()


def _get_json(session: requests.Session, url: str, timeout: float) -> Any:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def _parse_iso_ms(value: str | None) -> int:
    if not value:
        return 0
    try:
        normalized = value.replace("Z", "+00:00")
        return int(datetime.fromisoformat(normalized).timestamp() * 1000)
    except ValueError:
        return 0


def _iso_ms(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, UTC).isoformat(timespec="seconds")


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


if __name__ == "__main__":
    main()
