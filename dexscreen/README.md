# dexscreen

ETH old-coin revival monitor built around:

- on-chain pool-universe backfill from factory events
- block-range polling for swap activity
- per-pool market-cap snapshots from DexScreener pair endpoints
- alerting for "old coin revival" patterns such as Michael Jackson on 2026-04-22
- ETH 1-minute movers mode that self-calculates 1m diff from stored snapshots

## Quick start

1. Copy `config.example.json` to `config.json` and replace the RPC URL with your own stable Ethereum RPC if possible.
2. Backfill the pool universe:

```bash
python -m dexscreen.runner --config dexscreen/config.example.json --bootstrap --once
```

3. Run the minute poller:

```bash
python -m dexscreen.runner --config dexscreen/config.example.json
```

4. Run the ETH 1m movers mode:

```bash
python -m dexscreen.runner --config dexscreen/config.example.json --movers --once
```

Run that command once to seed snapshots, then run it again about a minute later to get self-calculated 1m diff output.

Alerts are written to:

- stdout
- `dexscreen/output/alerts.jsonl`

Movers output is written to:

- stdout
- `dexscreen/output/movers_latest.json`

## ETH Dex board rolling backtest

Run one real ETH DexScreener board cycle with the no-omission recall guard enabled by default:

```bash
python -m dexscreen.eth_board_backtest --once
```

Run the continuous minute loop with the same no-omission default:

```bash
python -m dexscreen.eth_board_backtest
```

Run a precision-only comparison without recall coverage:

```bash
python -m dexscreen.eth_board_backtest --precision-only
```

Run the historical filtered recall guard experiment:

```bash
python -m dexscreen.eth_board_backtest --recall-guard-filtered
```

Artifacts are written to:

- `dexscreen/output/eth_board_backtest.db`
- `dexscreen/output/eth_board_backtest_summary.json`
- `dexscreen/output/eth_board_scan_latest.json`

Important contract:

- discovery is the real DexScreener ETH `5m` / `1h` / `6h` positive board universe (`priceChange > 3%`)
- alert backtests use `alert_emitted_at` market cap as the baseline
- alert 1h / 6h outcome windows are still bounded by session T0: a T0+10m alert is judged on `T0+10m -> T0+60m` for 1h and `T0+10m -> T0+6h` for 6h
- a gold outcome must first cross `marketCap > 100_000` inside the T0-bounded 1h window
- 1h success is a double from alert MC; 6h success is a 5x from alert MC (`+400%` gain)
- severe-miss auditing is anchored to `first_seen_at`
- official hit/severe-miss logic uses real DexScreener `marketCap`, not `fdv`
- `--recall-guard` emits one fallback `recall_guard_v1` alert for any ETH positive-board session that precision did not alert, prioritizing zero severe misses over alert volume
- `--recall-guard-filtered` applies the current historical no-miss filter to the fallback lane; keep comparing it against raw `--recall-guard` before trusting it in production
- summaries include `success_optimization`: high-confidence and balanced `ENTER` tiers for success rate, plus a broader filtered recall tier for no-miss tuning while keeping the raw recall guard available
- strategy alert `decision_context` includes `success_tier`, `alert_action`, and `success_tier_gate` so downstream reports can separate `ENTER` candidates from `WATCH` recall coverage

## Scope of this first version

- Ethereum only
- Uniswap V2, Uniswap V3, SushiSwap V2 factory backfill
- alerts focus on old-coin revival, not generic new-pool breakouts
- market cap is recorded as `price_usd * normalized_total_supply`
- 1m movers discovery is seeded from DexScreener ETH pair ranking pages, while price snapshots and 1m diff use DexScreener pair data plus local snapshot history

## Important limitation

This version reaches toward full pool coverage on the supported DEXes, but it still depends on:

- an RPC that can serve log backfills and current block polling
- DexScreener pair endpoints for market-cap enrichment

If either source is incomplete or rate-limited, alerts can lag or be missed.

The bundled example config currently points at a public RPC (`https://eth.drpc.org`) that is good enough for smoke tests. For real 1-minute monitoring and factory backfills, use a dedicated RPC that reliably supports `eth_getLogs`.

The 1m movers path now relies on DexScreener discovery plus Debot web-session KOL enrichment from the local Chrome profile.

## ETH Dex ignition report gate

Reports are generated only for ETH DexScreener pairs that pass all hard-gate checks:

- `liquidity.usd >= 5_000`
- `priceChange.m5 > 15`
- `(marketCap or fdv) >= 10_000`
- `txns.m5.buys >= 2`

Promo, boost/profile-update, and 1m movers data remain visible as context but do not create reports by themselves. Debot is used only after the Dex hit to enrich KOL / smart-wallet priority; Debot is not a discovery source.

Report-run backtests also publish `enter_100_promotion`, a multi-system promotion layer for accuracy-first alerts. Historical promotion is not proof of forward accuracy by itself; promoted profiles must be locked into live monitoring and judged only on future outcomes.

Live `ENTER_100` uses only alert-time/T0 fields:

- source includes `dex_ignition`
- `marketCap/fdv <= 12_000`
- `liquidity.usd >= 5_000`
- `one_minute_diff_pct >= 50`
- `priceChange.m5 >= 60`
- `txns.m5.buys >= 5`

Outcome accounting is split:

- `success` / `hit_100` means price-only validation: peak MC reached at least +100% within the 1h window.
- `gold_dog_success` means true gold-dog validation: price hit **and** `holder_count > 100`.
- Missing `holder_count` or `holder_count <= 100` is not a gold dog, even if price doubled.

Strong missed candidates are tracked separately as forward audits. For example, a `dex_ignition` row with `priceChange.m5 >= 120` that does not pass `ENTER_100` is recorded as `SHADOW_M5_120`; shadow rows are used to find misses and improve the strategy, but they do not count as formal `ENTER_100` alerts.
