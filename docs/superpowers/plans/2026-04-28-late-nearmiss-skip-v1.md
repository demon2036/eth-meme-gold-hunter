# Late Near-Miss Skip V1 Plan

## Goal
Reduce low-value narrative adjudication load by skipping `promotable_near_miss` rows that are already in the `LATE_GOLD_WATCH` lane, so the async adjudication queue can focus on the smaller set of near-miss rows that still have realistic early-entry upside.

## Evidence
Live shadow evidence before this branch:
- `exp/narr-adjudication-metrics-v1` (`48083`) showed `31 done -> 31 fast_prefetch_no_promote`, then later `43 done -> 43 fast_prefetch_no_promote`
- current `promotable_near_miss` mix was highly concentrated in late-watch shapes
  - `48083`: 25 promotable near misses, 24 `LATE_GOLD_WATCH`, 1 `PRE_HOLDER_GOLD_WATCH`
  - `38083`: 24 promotable near misses, 23 `LATE_GOLD_WATCH`, 1 `PRE_HOLDER_GOLD_WATCH`
- `48083` promotable near-miss sample had `with_one_minute_diff_ge_20 = 0`
- implication: the narrative queue was spending most of its effort rejecting already-late watch-lane rows

## Scope
- keep shadow-source runtime, adjudication metrics, and concurrency behavior from `exp/narr-adjudication-metrics-v1`
- only change one rule:
  - if `candidate_class == promotable_near_miss` and the row is already `LATE_GOLD_WATCH`, do not schedule narrative adjudication
- preserve narrative adjudication for non-late near misses such as `PRE_HOLDER_GOLD_WATCH`
- preserve provenance by writing explicit decision metadata for skipped rows

## Implementation
- added `row_is_late_gold_watch_promotable_near_miss()` in `dexscreen/live_monitor.py`
- skipped rows now emit:
  - `decision_path = near_miss->quant_late_watch_skip`
  - `adjudicator_result = not_run_late_watch_skip`
  - `adjudicator_mode = quant_late_watch_skip`

## Verification
- new regression tests added in `dexscreen/tests/test_live_monitor_narrative_adjudication.py`
  - `test_late_gold_watch_promotable_near_miss_skips_narrative_queue`
  - `test_pre_holder_promotable_near_miss_still_schedules_narrative_queue`
- targeted bundle passed:
  - `PYTHONPATH=/home/john/eth/.worktrees/exp-late-nearmiss-skip-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_snapshot_metrics.py dexscreen/tests/test_live_coverage_observer.py dexscreen/tests/test_experiment_ledger.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_live_monitor_narrative_adjudication.py -k 'not test_live_monitor_snapshot_splits_raw_recall_misses_by_current_strategy_counterfactual'`
  - result: `85 passed, 1 deselected, 1 warning`

## Live Runtime
- branch: `exp/late-nearmiss-skip-v1`
- live API: `http://127.0.0.1:28083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.late_nearmiss_skip_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/late-nearmiss-skip-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_concurrency_late_skip`
- launch params:
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--adjudication-concurrency 3`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`
- branch-local observer was started for `28083`
- branch-local audit output was refreshed once:
  - `experiment_ledger.json`
  - `live_goal_completion_audit.json`

## Early Runtime Comparison
Comparison against `exp/narr-adjudication-metrics-v1` (`48083`) after launch:
- both branches saw `25` promotable near-miss rows in the same market phase
- `48083`
  - `late_skip_count = 0`
  - `adjudication_queue.known = 43`
  - `adjudication_summary.by_adjudicator_result.fast_prefetch_no_promote = 43`
- `28083`
  - `late_skip_count = 22`
  - `adjudication_queue.known = 3`
  - `adjudication_summary.by_adjudicator_result.fast_prefetch_no_promote = 3`
- interpretation:
  - the new rule removed most late-watch near-miss rows from narrative adjudication immediately
  - the branch still left a small non-late near-miss subset in the adjudication path

## Next Use
1. Let `28083` accumulate real formal outcome samples to test whether queue reduction changes actual gold ACC or recall.
2. Compare `28083` and `48083` in experiment ledger and observer outputs once more alerts complete.
3. If recall is unaffected, consider promoting the late-watch skip rule into the next stronger narrative branch.
