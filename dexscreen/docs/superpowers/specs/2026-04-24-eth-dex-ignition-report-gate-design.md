# ETH Dex Ignition Report Gate Design

## Objective

Only generate ETH meme investigation reports when DexScreener shows a real 5-minute ignition. Debot remains useful only after a Dex hit: it enriches the already-qualified token with KOL / smart-wallet priority data so the report queue works on the most important tokens first.

## User-approved hard gate

A token is report-eligible only when its primary ETH DexScreener pair satisfies all of these conditions at scan time:

- `liquidity.usd >= 5_000`
- `priceChange.m5 > 15`
- `(marketCap or fdv) >= 10_000`
- `txns.m5.buys >= 2`

There is no `volume.m5 >= 5_000` requirement.

## Source responsibilities

- DexScreener / local `dexscreen` logic is the only report discovery source.
- `eth_ignition_scan.py` owns the hard gate.
- `promo`, `boost`, `profileUpdate`, and `movers` may enrich the board/report context but must not auto-generate reports by themselves.
- Debot is an enrichment source only. It must not decide whether a token is report-eligible.

## Debot priority rule

For every hard-gated token, enrich Debot wallet data and compute report priority from KOL count and smart-wallet count:

```text
report_priority_score = max(kol_count, smart_wallet_count)
```

If the current Debot wallet endpoint does not expose a verified smart-wallet field, do not silently relabel `kol_hold_count` as smart wallets. Preserve `smart_wallet_count = 0` until the real field is identified.

## Non-goals

- Do not migrate BSC or Solana in this change.
- Do not keep Debot `new/completing/completed` semantics.
- Do not let manual enqueue bypass the Dex hard gate unless the owner explicitly asks later.
- Do not use broad fallback branches that hide malformed Dex or Debot payloads.
