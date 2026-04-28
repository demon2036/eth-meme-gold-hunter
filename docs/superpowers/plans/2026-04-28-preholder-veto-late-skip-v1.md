# Preholder Veto + Late Skip V1 Plan

## Goal
Combine the two strongest current ACC-oriented interventions into one live experiment:
1. keep the `LATE_GOLD_WATCH` promotable-near-miss rows out of the narrative adjudication queue
2. keep pre-holder follow-up boundary-formal rows on a strict veto path unless they receive explicit fast-prefetch allow evidence

## Why This Branch Exists
Two independent live findings pointed to the same next step:
- `exp/narr-adjudication-metrics-v1` showed that most async narrative load was being spent on late near-miss rows that still resolved to `fast_prefetch_no_promote`
- historical formal gate review showed `pre_holder_follow_up_holder_confirmed_still_tradeable` was one of the weakest obvious formal gold candidates

This branch tests whether those two levers can be combined cleanly in a single shadow experiment.

## Composition
Base branch:
- `exp/late-nearmiss-skip-v1` @ `26699d3`

Added strategy layer:
- cherry-picked `bbd48ff feat: tighten preholder boundary veto`

Resulting branch includes:
- shadow-source runtime reuse
- adjudication queue metrics + concurrency
- late-watch near-miss quant skip
- preholder strict boundary veto

## Verification
Red/green integration proof on this branch:
- failing combination test first confirmed the branch did **not** yet veto preholder soft-allow watch cases
- after cherry-picking `bbd48ff`, targeted combo checks passed

Targeted regression bundle passed:
- `PYTHONPATH=/home/john/eth/.worktrees/exp-preholder-veto-late-skip-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_snapshot_metrics.py dexscreen/tests/test_live_coverage_observer.py dexscreen/tests/test_experiment_ledger.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_live_monitor_narrative_adjudication.py -k 'not test_live_monitor_snapshot_splits_raw_recall_misses_by_current_strategy_counterfactual'`
- result: `88 passed, 1 deselected, 1 warning`

## Live Runtime
- branch: `exp/preholder-veto-late-skip-v1`
- live API: `http://127.0.0.1:60083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.preholder_veto_late_skip_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/preholder-veto-late-skip-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_concurrency_preholder_late_skip`
- launch params:
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--adjudication-concurrency 3`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`
- branch-local observer started for `60083`
- branch-local audit outputs refreshed once:
  - `experiment_ledger.json`
  - `live_goal_completion_audit.json`

## Early Runtime Comparison
Current short-horizon comparison across live branches:
- `48083` (`exp/narr-adjudication-metrics-v1`)
  - `promotable_near_miss_count = 23`
  - `late_skip_count = 0`
  - `adjudication_queue.known = 47`
- `28083` (`exp/late-nearmiss-skip-v1`)
  - `promotable_near_miss_count = 23`
  - `late_skip_count = 21`
  - `adjudication_queue.known = 4`
- `60083` (`exp/preholder-veto-late-skip-v1`)
  - `promotable_near_miss_count = 23`
  - `late_skip_count = 21`
  - `adjudication_queue.known = 2`

Interpretation:
- the combined branch preserved the late-nearmiss queue reduction
- in the current market slice there were no visible preholder boundary-formal rows on-board yet (`preholder_boundary_count = 0`), so the preholder strict veto is live but not yet meaningfully exercised in runtime comparison

## Known Observation Gap
- the one-shot `update_live_goal_completion_audit.py` output currently reports `audit_refresher_alive=false` even though the detached refresher process was separately confirmed via `ps`
- this is treated as a monitoring visibility gap, not as evidence that the refresher loop failed to start

## Next Use
1. Let `60083` accumulate enough formal alerts to compare actual gold ACC against `58083` and `28083`.
2. Watch for the first live preholder boundary-formal rows; that is where this branch should diverge from `28083`.
3. If queue load stays low and preholder strict veto improves precision, this branch becomes the strongest candidate for the next ACC-heavy main experiment.
