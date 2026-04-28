# ETH DexScreener Rolling Backtest Design

**Status:** Draft for review
**Date:** 2026-04-25

## Goal

Build a continuously running local system that:

1. Scans the real DexScreener ETH `5m` / `1h` / `6h` ranking boards every minute.
2. Persists the real positive (`priceChange > 3%`) board universe locally as evidence.
3. Emits strategy alerts with the **real DexScreener `marketCap` at the actual alert emission time**.
4. Runs rolling **1h** and **6h** backtests for every emitted alert from the actual alert time, bounded by the original session T0 windows.
5. Audits whether the system missed later “gold dog” winners that entered the observed board universe but never received an alert in time.

The first-principles objective is not “generate many alerts.” The objective is:

- every emitted alert should be defensible against later real outcome data; and
- obvious later winners should not slip through without being alerted beforehand.

## Non-Goals

- Replacing the existing `live_monitor` promo/report workflow.
- Building a generalized multi-chain framework in this iteration.
- Using approximate third-party aggregates as the primary source of truth.
- Treating DexScreener pair pages as permanent API contracts without fallback logic.

## Hard Success Criteria

The system is only considered correct if it satisfies all of the following:

1. **Real board capture**
   - Every minute, fetch DexScreener ETH ranking pages for `priceChangeM5`, `priceChangeH1`, and `priceChangeH6`.
   - Extract and persist only rows whose relevant timeframe change is `> 3%`.
   - Persist raw evidence of the board rows seen at that minute.

2. **Real alert timing**
   - An alert is anchored at `alert_emitted_at`, not `first_seen_at`.
   - `alert_market_cap_usd` must be recorded at the actual alert emission timestamp.
   - This directly matches the user contract: if an agent takes 10 minutes to decide, the alert uses the market cap 10 minutes later.

3. **Rolling 1h/6h backtest**
   - For each alert, compute the real observed peak market cap within:
     - `alert_emitted_at` → `session.first_seen_at + 1h`
     - `alert_emitted_at` → `session.first_seen_at + 6h`
   - This matches the T0 contract: if the session starts at `T0` and the alert is emitted at `T0+10m`, the alert baseline is `marketCap@T0+10m`, the 1h peak window is `T0+10m -> T0+60m`, and the 6h peak window is `T0+10m -> T0+6h`.
   - Persist peak timestamps and gain percentages for both windows.

4. **Hit definition**
   - An alert is a valid hit only when both are true:
     - `peak_market_cap_usd_1h > 100_000`
     - and either:
       - `gain_pct_1h >= 100`, or
       - `gain_pct_6h >= 400` (`5x` from alert MC)
   - All hit-rule market-cap fields above refer to real DexScreener `marketCap`, never `fdv`.

5. **Severe miss definition**
   - If a token later satisfies the same “gold dog” standard from the locally observed board universe,
     and the system had **no alert emitted before the decisive qualification timestamp**,
     that session is a `severe_miss`.

## Current Codebase Reality

The existing `dexscreen` package already provides useful building blocks:

- `MarketApiClient` for pair and token-pair snapshots
- SQLite-backed `DexscreenStore`
- `eth_ignition_scan.py` and `poll_movers_once()` scanning patterns
- `live_monitor.py` outcome surfacing
- existing tests around store, runner, movers, and ignition scanning

However, the current implementation does **not** yet satisfy the requested objective because it lacks:

- a dedicated minute-by-minute persisted universe for `5m` / `1h` / `6h` boards
- a clean separation between `first_seen_at` and `alert_emitted_at`
- native `6h` alert outcomes
- severe-miss auditing tied to the observed board universe
- a purpose-built loop for “scan -> track -> alert -> evaluate -> audit”

## Core Design Decisions

### 1. Dedicated service, not more `live_monitor` accretion

Create a dedicated ETH board backtest service inside `dexscreen` that reuses existing HTTP/model/store primitives, but is operationally separate from the promo/report monitor.

Why:

- the new requirement is about evidence-grade board capture and backtesting, not narrative reports
- mixing those concerns into `live_monitor.py` would make alert timing and outcome logic harder to trust
- a dedicated runner makes the data model, tests, and operational commands much clearer

### 2. Two timestamps, two different responsibilities

Each tracked token session must preserve both:

- `first_seen_at`
  - first minute when the token appears in the observed positive board universe
  - used for coverage and severe-miss auditing
- `alert_emitted_at`
  - the real time the strategy or agent actually emits an alert
  - used as the backtest anchor

This is the most important correctness contract in the design.

### 3. Board evidence and token tracking are separate layers

The system must not assume “board row = enough for later backtest.”

Instead:

- board scans persist what DexScreener ranked at each minute
- token tracking persists the minute-by-minute market-cap evolution used for outcome evaluation

This separation is required because a token can disappear from the current board but still make its decisive move later within the alert’s 1h/6h windows.

### 4. Real outcome logic uses `marketCap`, not `fdv`

The user requirement is explicitly about market cap. Therefore:

- real alert emission rules use DexScreener `marketCap` only
- rolling 1h/6h hit evaluation uses DexScreener `marketCap` only
- session-level gold-dog qualification uses DexScreener `marketCap` only
- `fdv` may be stored for operator context, but it is never substituted into official alert, hit, or severe-miss logic

Rows or snapshots without usable `marketCap` are still persisted as evidence, but they cannot by themselves satisfy alert gates or gold-dog evaluation gates.

### 5. Token-level tracking uses the current primary pair

DexScreener board discovery is pair-based, but the requested objective is about whether the token became a winner.

So:

- board capture stores the source pair exactly as seen
- active session tracking follows the token’s current primary pair via DexScreener token-pairs lookup
- if token-pairs lookup fails, fallback to the most recent known pair seen by the scanner

This keeps discovery faithful to the board while making market-cap tracking robust to liquidity migration.

## System Architecture

### Component A: Board Scanner

Responsibility:

- fetch DexScreener ETH ranking pages for:
  - `rankBy=priceChangeM5`
  - `rankBy=priceChangeH1`
  - `rankBy=priceChangeH6`
- parse the page payload from `window.__SERVER_DATA`
- extract ordered ranking rows
- retain only rows where the relevant timeframe change is `> 3%`
- persist:
  - scan metadata
  - raw board rows
  - normalized extracted fields

Key stored fields per row:

- `scan_run_id`
- `scanned_at_ts`
- `timeframe` (`m5` / `h1` / `h6`)
- `board_rank`
- `pair_address`
- `token_address`
- `symbol`
- `token_name`
- `price_change_pct`
- `market_cap_usd`
- `fdv_usd`
- `liquidity_usd`
- `price_usd`
- `raw_json`

Operational note:

- DexScreener page content is not strict JSON; the scanner must normalize constructs such as `undefined` and `new URL(...)`.
- This page-parser path is the evidence source for board membership and rank ordering.
- Persist `marketCap` and `fdv` separately when available.
- Rows without usable real `marketCap` are still persisted as board evidence, but they are not eligible for real alert emission until a usable real `marketCap` appears.

### Component B: Session Registry

Responsibility:

- deduplicate board sightings into token sessions
- create/update one active session per token
- preserve the first time the token entered the positive observed universe

Session lifecycle:

1. Token first appears on any qualifying board row -> create session.
2. Record `first_seen_at`, `first_seen_market_cap_usd`, and source board context.
3. Keep the session active until:
   - `6h` after the latest emitted alert for that session, or
   - `6h` after the first seen timestamp if no alert has ever been emitted and the session is still under audit
4. Mark session finalized once all relevant windows have closed and severe-miss audit is complete.
5. If the same token re-enters the observed board universe after its previous session has finalized, create a **new** session rather than reopening the old one.

Session baseline rule for coverage auditing:

- `first_seen_market_cap_usd` uses the board row’s real `marketCap` if present at the first-seen minute.
- If the first board row has no real `marketCap`, use the earliest tracked snapshot captured at or after `first_seen_at` during that first cycle as `session_baseline_market_cap_usd`.
- If no real `marketCap` becomes available during the session’s observable life, the session is still persisted as board evidence, but it cannot qualify as a gold dog and cannot become a severe miss.

Time-anchor rule:

- `session_start_ts` is always `first_seen_at`
- `session_baseline_ts` is:
  - `first_seen_at` when the first-seen board row already has real `marketCap`
  - otherwise the earliest tracked snapshot timestamp with real `marketCap` captured during the same first-seen cycle
- the 1h and 6h qualification windows always run from `first_seen_at`, not from `session_baseline_ts`
- gains are always computed from `session_baseline_market_cap_usd` to peaks observed inside those `first_seen_at`-anchored windows

### Component C: Minute Tracker

Responsibility:

- once a token session exists, collect minute-level market-cap snapshots until the session is finalizable
- use `fetch_primary_pair_for_token()` as the default source
- fallback to the latest known pair from board capture when needed

Stored tracking fields:

- `token_address`
- `tracked_at_ts`
- `pair_address`
- `source_kind` (`token_primary_pair` / `board_pair_fallback`)
- `market_cap_usd`
- `fdv_usd`
- `liquidity_usd`
- `price_usd`
- `volume_m5_usd`
- `volume_h1_usd`
- `price_change_m5_pct`
- `price_change_h1_pct`
- `raw_json`

The tracker is the authoritative source for 1h/6h peak computation.

### Component D: Alert Engine

Responsibility:

- evaluate tracked sessions against a pluggable strategy
- emit real alerts only when the strategy says so
- persist the exact decision context

Version 1 strategy structure:

- `precision_v1`
  - real emitted alerts intended to optimize precision

Future optional work after the first implementation:

- `coverage_shadow_v1`
- `all_seen_baseline`

Those are not required for the first shippable version. The first implementation only needs one real strategy plus the severe-miss audit.

Version 1 default real-alert policy:

- evaluate once per minute using the latest tracked snapshot for the active session
- emit at most one real alert per session per strategy
- require:
  - usable real `market_cap_usd`
  - usable `liquidity_usd`
  - `market_cap_usd <= 100_000`
  - `liquidity_usd >= 5_000`
  - and at least one of:
    - session currently present on the `m5` board with `price_change_pct >= 15`
    - session currently present on at least **two** of the positive boards (`m5`, `h1`, `h6`)
    - session currently present on the `h1` board with `price_change_pct >= 20`

Why this is the shipped default:

- it is conservative enough to avoid alerting every `> 3%` board row
- it favors low-to-mid cap tokens that can still satisfy the requested gold-dog outcome
- it uses only fields that are already captured from the real boards and tracked snapshots
- it is simple enough to verify and later tune with real precision / severe-miss data

Real alert records must include:

- `strategy_name`
- `token_address`
- `pair_address`
- `alert_emitted_at`
- `alert_market_cap_usd`
- `alert_price_usd`
- `alert_source_session_id`
- `decision_context_json`

Important:

- no backtest is anchored to `first_seen_at` unless that is also when the real strategy emitted the alert
- a token may be tracked for minutes before an alert is emitted
- real alerts may only emit from:
  - fresh current-cycle board evidence, and
  - a fresh current-cycle tracked snapshot

### Component E: Rolling Outcome Evaluator

Responsibility:

- for every real emitted alert, continuously recompute the alert’s 1h and 6h windows from tracked snapshots
- update the persisted evaluation as new minute snapshots arrive

For each alert, store:

- `peak_market_cap_usd_1h`
- `peak_market_cap_ts_1h`
- `gain_pct_1h`
- `peak_market_cap_usd_6h`
- `peak_market_cap_ts_6h`
- `gain_pct_6h`
- `outcome_status`
- `is_hit`
- `evaluated_at_ts`

Status progression:

- `pending_1h`
- `pending_6h`
- `hit_1h`
- `hit_6h`
- `miss_low_peak_mc`
- `miss_6h`

Hit logic:

```text
peak_market_cap_usd_1h > 100_000
AND (
  gain_pct_1h >= 100
  OR
  gain_pct_6h >= 400
)
```

Interpretation:

- the 1h peak market cap gate is mandatory
- 1h or 6h gain can satisfy the performance leg; 6h “5x” is represented as `+400%` gain from the alert baseline MC
- alert outcome windows start at `alert_emitted_at` but end at the original session T0 boundaries (`T0+1h` and `T0+6h`)
- evaluation remains pending until enough time has elapsed to know the answer

### Component F: Severe-Miss Auditor

Responsibility:

- examine every tracked session in the observed board universe
- determine whether the session later became a gold dog by the same standard
- determine whether the system emitted an alert early enough

Session-level gold outcome evaluator:

- compute a session outcome from the session baseline timestamp and baseline market cap
- use:
  - `session_start_ts = first_seen_at`
  - `session_start_ts` is the fixed time anchor for the 1h/6h windows
  - `session_baseline_market_cap_usd`
  - `session_baseline_ts`, which may be later than `first_seen_at` but only within the same first-seen cycle
  - tracked snapshots from `session_start_ts -> session_start_ts + 1h`
  - tracked snapshots from `session_start_ts -> session_start_ts + 6h`

Stored `session_gold_outcomes` fields:

- `session_id`
- `token_address`
- `first_seen_at`
- `session_baseline_ts`
- `session_baseline_market_cap_usd`
- `peak_market_cap_usd_1h`
- `peak_market_cap_ts_1h`
- `gain_pct_1h`
- `peak_market_cap_usd_6h`
- `peak_market_cap_ts_6h`
- `gain_pct_6h`
- `qualification_path` (`1h` / `6h` / ``)
- `decisive_qualification_ts`
- `qualifies_gold_dog`
- `outcome_status`
- `evaluated_at_ts`

Session outcome statuses:

- `pending_1h`
- `pending_6h`
- `qualified_1h`
- `qualified_6h`
- `unqualified_6h`
- `unqualified_missing_baseline_market_cap`

Session gold-dog rule:

```text
session_peak_market_cap_usd_1h > 100_000
AND (
  session_gain_pct_1h >= 100
  OR
  session_gain_pct_6h >= 400
)
```

The decisive qualification timestamp is:

- `peak_market_cap_ts_1h` when the session qualifies via the 1h gain path
- otherwise `peak_market_cap_ts_6h` when the session qualifies via the 6h gain path

If `session_baseline_market_cap_usd` is unavailable, the session remains non-qualifiable and cannot produce a severe miss.

Worked example:

- `first_seen_at = 10:00:00`
- the 10:00 board row has no real `marketCap`
- a tracked snapshot at `10:00:22` captures the first real `marketCap`, so:
  - `session_start_ts = 10:00:00`
  - `session_baseline_ts = 10:00:22`
  - `session_baseline_market_cap_usd = marketCap@10:00:22`
- the 1h window is still `10:00:00 -> 11:00:00`
- the 6h window is still `10:00:00 -> 16:00:00`
- `gain_pct_1h` and `gain_pct_6h` use `marketCap@10:00:22` as the denominator
- decisive qualification timestamps must still fall inside the `first_seen_at`-anchored windows above

Qualification timestamps:

- if the session satisfies the hit condition via the 1h path, the decisive timestamp is `peak_market_cap_ts_1h`
- if the session only satisfies the gain condition via the 6h path, the decisive timestamp is `peak_market_cap_ts_6h`

A session is a `severe_miss` when:

1. the session qualifies as a gold dog from local tracked data, and
2. there is no real emitted alert for that session with:
   - `alert_emitted_at <= decisive_qualification_ts`

Stored severe-miss fields:

- `session_id`
- `token_address`
- `first_seen_at`
- `first_seen_market_cap_usd`
- `decisive_qualification_ts`
- `qualification_path` (`1h` / `6h`)
- `peak_market_cap_usd_1h`
- `gain_pct_1h`
- `peak_market_cap_usd_6h`
- `gain_pct_6h`
- `miss_reason`

This lets the system report both:

- “how many alerts were good?”
- “how many obvious winners were missed?”

## Persistence Model

The first implementation should extend the SQLite store with dedicated tables for this workflow.

### Required Tables

1. `board_scan_runs`
   - one row per minute scan cycle

2. `board_scan_rows`
   - one row per qualifying board entry (`timeframe change > 3%`)

3. `tracked_sessions`
   - one row per token session being audited

4. `tracked_snapshots`
   - minute-level market-cap observations used for evaluation

5. `strategy_alerts`
   - one row per real emitted alert

6. `alert_evaluations`
   - rolling 1h/6h outcomes for each alert

7. `session_gold_outcomes`
   - session-level gold-dog qualification summary anchored to `first_seen_at`

8. `severe_misses`
   - sessions that became gold dogs without an in-time alert

9. `runtime_state`
   - loop timestamps / last successful scan / health metadata

### JSON Artifacts

SQLite is the query backbone, but the system should also write small JSON artifacts for inspection:

- `dexscreen/output/eth_board_scan_latest.json`
- `dexscreen/output/eth_board_backtest_summary.json`
- optionally per-scan JSONL or minute-stamped snapshots under `dexscreen/output/eth_board_scans/`

These files are operational aids, not the sole source of truth.

## Runtime Loop

One cycle every 60 seconds:

1. Scan `m5`, `h1`, `h6` boards and persist evidence.
2. Upsert/update tracked sessions from newly observed board rows.
3. Refresh minute snapshots for all active tracked sessions.
4. Run alert strategy evaluation.
5. Recompute rolling alert outcomes.
6. Recompute session-level gold-dog qualification and severe misses.
7. Write summary artifact.

The system should continue even if one source request fails during a single cycle:

- persist a warning in runtime state
- keep previous sessions alive
- do not silently fabricate missing data

## Operational Commands

The first implementation should provide two explicit entry points:

1. **Single cycle / smoke run**
   - run one full scan/track/evaluate cycle and exit
   - used by tests and real smoke verification

2. **Continuous daemon**
   - run the cycle every 60 seconds
   - suitable for long-running local collection

## Testing Strategy

The implementation plan must cover these tests before production code is added:

1. Board page parsing
   - parse `window.__SERVER_DATA`
   - normalize non-JSON constructs
   - extract timeframe-specific positive rows

2. Session creation
   - first seen timestamp and MC are preserved correctly

3. Alert timing
   - an alert emitted after delayed decision uses the later MC and later timestamp

4. 1h/6h peak evaluation
   - compute both windows correctly from tracked snapshots

5. Hit qualification
   - pass only when `1h peak MC > 100k` and gain rule passes

6. Severe miss audit
   - session becomes gold dog without timely alert -> severe miss
   - session becomes gold dog with timely alert -> not a severe miss

7. End-to-end smoke run
   - real DexScreener ETH scan persists rows locally and produces summary output

## Failure Handling

The design intentionally avoids fake fallback-heavy behavior.

Allowed resilience:

- continue loop if one timeframe scan fails
- fallback from token-primary-pair tracking to latest known board pair
- preserve warnings and partial-success state

Disallowed behavior:

- inventing market-cap values when DexScreener data is absent
- substituting `fdv` into real market-cap logic
- pretending a scan succeeded without persisted evidence
- silently converting unresolved alerts into hits or misses

## How This Design Supports Ongoing Optimization

This design is meant to support repeated strategy tuning without losing factual ground truth.

Because it preserves:

- full observed board universe
- first seen time
- real alert emission time
- minute-level tracked market-cap history
- alert outcomes
- severe misses

the system can later compare alternative strategies against the same local reality instead of rescanning history from memory.

## Open Decisions Explicitly Closed by This Spec

The following decisions are intentionally fixed here so the implementation plan stays unambiguous:

1. **Backtest anchor**
   - use `alert_emitted_at` for the alert MC baseline and window start, not `first_seen_at`
   - still end alert 1h/6h windows at the original session T0 boundaries (`first_seen_at + 1h` and `first_seen_at + 6h`)

2. **Coverage audit anchor**
   - use `first_seen_at`

2a. **Coverage baseline market-cap source**
   - use real DexScreener `marketCap` only
   - if the first board row lacks it, use the earliest tracked snapshot with real `marketCap` from the same first-seen cycle
   - if no real `marketCap` is ever captured, the session cannot qualify or become a severe miss

3. **Discovery universe**
   - real DexScreener ETH ranking pages for `5m` / `1h` / `6h`

4. **Positive board filter**
   - keep only rows with timeframe change `> 3%`

5. **Hit rule**
   - `peak_market_cap_usd_1h > 100_000`
   - and (`gain_pct_1h >= 100` or `gain_pct_6h >= 400`, where `400` means `5x` from baseline)

6. **Severe miss rule**
   - later qualified gold dog from observed universe
   - no alert emitted by or before decisive qualification timestamp

This closes the core ambiguity that would otherwise make implementation and evaluation drift.
