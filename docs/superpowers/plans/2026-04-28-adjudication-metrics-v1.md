# Adjudication Metrics V1 Plan

## Goal
Expose adjudication-specific runtime metrics so experiment branches can be compared using the correct queue and decision signals instead of overloading the report queue field.

## Scope
- keep existing `queue` payload for compatibility
- add explicit `report_queue`, `adjudication_queue`, and `adjudication_summary`
- propagate those metrics into observer, audit, and experiment ledger outputs
- verify with targeted tests only; do not change alert decisions in this branch


## Shadow Runtime Status
- shared-source shadow mode was cherry-picked onto this branch via commit `4b4ef9e`
- live instance launched in shadow mode on `http://127.0.0.1:48083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch params:
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--adjudication-concurrency 3`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_adj_metrics_shadow_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-adjudication-metrics-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_concurrency_metrics`

## Verification
- targeted shadow + metrics regression bundle passed with the one known inherited exclusion:
  - `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-adjudication-metrics-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_snapshot_metrics.py dexscreen/tests/test_live_coverage_observer.py dexscreen/tests/test_experiment_ledger.py dexscreen/tests/test_live_goal_completion_audit.py -k 'not test_live_monitor_snapshot_splits_raw_recall_misses_by_current_strategy_counterfactual'`
  - result: `71 passed, 1 deselected, 1 warning`
- pre-existing failure was confirmed on pre-cherry-pick commit `c9fabfe` via isolated replay of `test_live_monitor_snapshot_splits_raw_recall_misses_by_current_strategy_counterfactual`; shadow mode did not introduce that failure

## Live Payload Evidence
- verified runtime sample after launch:
  - `runtime_status=ok`
  - `last_error=`
  - `last_source_timings_sec={shadow_upstream_fetch, merge_enrich}`
  - `report_queue`, `adjudication_queue`, and `adjudication_summary` are present in `/api/live`
- initial live sample showed:
  - `adjudication_queue.depth=18`
  - `adjudication_queue.running=3`
  - `adjudication_summary.by_candidate_class.promotable_near_miss=21`
  - `adjudication_summary.by_adjudicator_result.fast_prefetch_no_promote=3`

## Runtime Topology Change
- after this branch came online, the pure shadow canary `http://127.0.0.1:60883/api/live` was retired
- active lines now emphasize strategy comparison instead of infra-only duplication:
  - baseline `18083`
  - evidence `38083`
  - adj-metrics shadow `48083`
  - preholder shadow `58083`

## Next Use
1. Watch whether `adjudication_queue` backlog drains materially faster than the single-worker evidence branch.
2. Compare near-miss promotion / veto mix against baseline and preholder-shadow in experiment ledger and live audits.
3. Use queue evidence to decide whether concurrency or candidate triage should be the next ACC/recall lever.
