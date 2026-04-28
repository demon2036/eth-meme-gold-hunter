# Shared Source Shadow V1 Plan

## Goal
Let experimental branches reuse a baseline live monitor feed instead of independently fetching DexScreener sources, so we can keep multiple strategy experiments online without triggering upstream 429 rate limits.

## Problem
Running many full-fetch live monitors in parallel degraded the whole system:
- baseline and multiple experiments started returning DexScreener 429 errors
- experimental lines interfered with baseline data quality
- simply increasing scan intervals was not enough

## Scope
- add an optional `DEXSCREEN_UPSTREAM_LIVE_API_URL` / shadow-source mode
- in shadow mode, consume upstream `board` and `sources` from another live API instead of refetching DexScreener
- sanitize upstream board rows so local adjudication / alert logic can run independently
- preserve local store / outcomes / observer / audit / ledger behavior
- use this mode for future parallel strategy branches

## Tasks
1. Add failing tests for shadow-source scan mode.
2. Implement upstream live API ingestion and board sanitization.
3. Keep full-fetch mode as the default path.
4. Verify a shadow experiment can run from baseline feed without external-source 429 pressure.


## Status
- implemented optional `DEXSCREEN_UPSTREAM_LIVE_API_URL` shadow-source mode in `dexscreen/live_monitor.py`
- shadow scans now reuse upstream `/api/live` `sources`; when `sources` are missing, they rebuild source payloads from upstream `board[*].source_rows`
- upstream-local adjudication / provenance / report state fields are stripped before local merge + enrich
- default full-fetch mode remains unchanged when `DEXSCREEN_UPSTREAM_LIVE_API_URL` is unset
- `dexscreen/output/manage_live_monitor_12h.py` now bootstraps missing `live_monitor_forward_config.json` from `dexscreen/config.example.json`

## Verification
- targeted shadow-mode red/green tests added in `dexscreen/tests/test_live_monitor_queue_reports.py`
- queue + snapshot + source + contract + manager verification bundle passed:
  - `PYTHONPATH=/home/john/eth/.worktrees/exp-shared-source-shadow-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py`
  - result: `33 passed, 1 warning`

## Live Runtime
- baseline upstream feed: `http://127.0.0.1:18083/api/live`
- shadow experiment live API: `http://127.0.0.1:60883/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.shared_source_shadow_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/shared-source-shadow-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=quant_only`
- verified runtime sample after launch:
  - `runtime_status=ok`
  - `last_error=`
  - `last_source_timings_sec={shadow_upstream_fetch, merge_enrich}`
  - sample row provenance uses `strategy_branch=exp/shared-source-shadow-v1`

## Next Use
1. Relaunch future strategy branches in shadow mode instead of full-fetch mode.
2. Migrate the highest-value ACC branch (likely preholder-veto or later adjudication variants) onto upstream shadow feed first.
3. Continue comparing formal ACC / gold recall without reintroducing DexScreener 429 pressure.
