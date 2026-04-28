# Experiment Runtime Measurement Notes

**Date:** 2026-04-28  
**Scope:** `exp/narr-boundary-v1` parallel live experiment runtime

## Why this note exists

The first narrative-adjudication experiment was successfully split into a branch-local live monitor on port `28083`, but the surrounding measurement stack was still implicitly pinned to the baseline runtime on port `18083`.

That created a false sense of experiment observability:

- the experiment monitor was live,
- but the coverage observer still defaulted to the baseline API,
- the audit script still defaulted to the baseline API,
- and stale PID files could make branch-local observer state look alive when it was not.

For AutoResearch-style branch ratchets, that is unacceptable. Every experiment must be able to:

1. run its own live monitor,
2. emit its own observer stream,
3. refresh its own audit output,
4. write its own experiment ledger, and
5. prove which strategy produced which alert.

## What changed

### 1. Observer runtime overrides

`dexscreen/output/live_coverage_observer_12h.py` now supports:

- `DEXSCREEN_LIVE_API_URL`
- `DEXSCREEN_RUNTIME_OUTPUT_ROOT`
- `DEXSCREEN_COVERAGE_OBSERVER_OUT_PATH`
- `DEXSCREEN_OBSERVER_DURATION_SEC`

This allows a branch-local observer to watch `28083` instead of silently reading `18083`.

### 2. Audit API override

`dexscreen/output/update_live_goal_completion_audit.py` now supports:

- `DEXSCREEN_LIVE_API_URL`

This lets branch-local audits and experiment ledgers reflect the experiment monitor instead of the baseline monitor.

### 3. Detached observer manager

Added `dexscreen/output/manage_live_coverage_observer_12h.py` so the observer can be started/stopped/status-checked like the detached live monitor.

Important runtime property:

- PID validation rejects reused / unrelated processes instead of treating any living PID as a healthy observer.

This mirrors the earlier hardening done for `manage_live_monitor_12h.py`.

## Current branch-local experiment layout

### Baseline

- branch: `mainline/quant-baseline`
- monitor API: `http://127.0.0.1:18083/api/live`

### Experiment

- branch: `exp/narr-boundary-v1`
- monitor API: `http://127.0.0.1:28083/api/live`
- observer output: `dexscreen/output/live_coverage_observer_12h.jsonl`
- audit output: `dexscreen/output/live_goal_completion_audit.json`
- ledger output: `dexscreen/output/experiment_ledger.json`

## Operational takeaway

When starting a new parallel experiment branch, do **not** stop after bringing up the branch-local monitor.

The minimum valid experiment runtime now means:

1. branch-local live monitor is online,
2. branch-local coverage observer is online,
3. branch-local audit refresh can read the branch-local API,
4. branch-local experiment ledger writes experiment-tagged outputs.

If any of those still point at the baseline runtime, the experiment is not yet independently measurable.

## Next logical experiment

With branch-local measurement now separated correctly, the next high-value step is to replace the narrative-adjudication timeout scaffold with a real lightweight evidence-driven adjudicator so `promotable_near_miss` rows can be explicitly promoted or rejected using real fast evidence rather than timeout defaults.
