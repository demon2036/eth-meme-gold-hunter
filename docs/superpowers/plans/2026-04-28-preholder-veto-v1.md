# Preholder Veto V1 Plan

## Goal
Improve formal gold ACC by tightening the historically weak pre-holder follow-up formal path.

## Evidence
Historical root-db gate analysis:
- `pre_holder_follow_up_holder_confirmed_still_tradeable`
- completed alerts: 43
- 1h gold rate: 6.98%

## Scope
- keep existing fast-prefetch adjudication path
- only change boundary-formal handling for pre-holder follow-up rows
- require stronger evidence to allow formalization
- keep other boundary paths unchanged

## Tasks
1. Add failing tests for strict pre-holder veto behavior.
2. Implement a pre-holder-specific strict override in adjudication.
3. Run targeted regression.
4. If green, decide whether to launch a dedicated pre-holder-veto live instance.


## Shadow Runtime Status
- shared-source shadow mode was cherry-picked onto this branch via commit `a273f04`
- live instance launched in shadow mode on `http://127.0.0.1:58083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.preholder_veto_shadow_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/preholder-veto-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=boundary_only`
- verified runtime sample after launch:
  - `runtime_status=ok`
  - `last_error=`
  - `last_source_timings_sec={shadow_upstream_fetch, merge_enrich}`
  - sample row provenance uses `strategy_branch=exp/preholder-veto-v1`

## Verification Notes
- shadow/core regression bundle passed on this branch:
  - `PYTHONPATH=/home/john/eth/.worktrees/exp-preholder-veto-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_preholder_promotion.py dexscreen/tests/test_live_monitor_narrative_adjudication.py`
  - result on this run: `48 passed, 7 failed, 1 warning`
- the 7 failures are all from `test_live_monitor_preholder_promotion.py` and were confirmed to be pre-existing on pre-cherry-pick commit `bbd48ff`; they are not introduced by shadow mode

## Next Use
1. Keep this branch online as the ACC-focused shadow experiment.
2. Compare its formal outcome mix against baseline/evidence using experiment ledger and live audit outputs.
3. Triage the pre-existing `test_live_monitor_preholder_promotion.py` debt separately from shadow infrastructure work.
