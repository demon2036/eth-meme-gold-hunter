# Narrative Evidence Preholder Still-Tradeable Veto V1 Plan

## Goal
Improve formal gold-dog ACC by removing a narrow, currently toxic boundary-formal family from the `exp/narr-evidence-v1` strategy:
- `pre_holder_follow_up_reason = pre_holder_follow_up_holder_confirmed_still_tradeable`

This branch keeps the evidence-driven narrative adjudication frame, but vetoes this specific still-tradeable pre-holder follow-up lane before it can become a formal `ENTER_100`.

## Evidence
Recent local root-db review before implementation showed:
- last 24h settled formal alerts: `107`
- all `PRE_HOLDER_FOLLOW_UP` formals: `38 total / 35 bad / 3 gold`
- exact reason `pre_holder_follow_up_holder_confirmed_still_tradeable`: `9 total / 9 bad / 0 gold`
- last 2h matured slice for that same reason: `3 total / 3 bad / 0 gold`

This made the still-tradeable pre-holder lane the cleanest currently active narrow false-positive cluster worth a dedicated veto experiment.

## Strategy Scope
Base branch:
- `exp/narr-evidence-v1` @ `86abab5`

New strategy layer:
- if a boundary-formal row carries
  - `pre_holder_follow_up_reason = pre_holder_follow_up_holder_confirmed_still_tradeable`
- then any allow-style narrative adjudication outcome is overridden to
  - `decision = VETO_FORMAL`
  - `adjudicator_result = preholder_still_tradeable_veto`

Non-goals for this branch:
- do **not** widen to all pre-holder follow-up reasons
- do **not** change hard-pass quant formals
- do **not** add late-nearmiss skip here; keep causality isolated

## Composition
Branch:
- `exp/narr-evidence-preholder-v1`

Commits:
- `0d22935 feat: veto still-tradeable preholder boundary rows`
- `bc8823f feat: add shared-source shadow live monitor mode`

Key touched files:
- `dexscreen/live_monitor.py`
- `dexscreen/live_monitor_narrative_adjudication.py`
- `dexscreen/tests/test_live_monitor_narrative_adjudication.py`

## Verification
Red/green proof:
- added failing test proving a still-tradeable pre-holder boundary row was previously allowed when fast prefetch returned `ENTER_SMALL`
- after the patch, that same test passes and the row is vetoed with `preholder_still_tradeable_veto`

Targeted bundle passed on this branch:
- `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-preholder-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_narrative_adjudication.py`
- result: `45 passed, 1 warning`

## Live Runtime
- branch: `exp/narr-evidence-preholder-v1`
- live API: `http://127.0.0.1:62083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_evidence_preholder_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-evidence-preholder-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_preholder_still_tradeable_veto`
- launch params:
  - `--host 127.0.0.1`
  - `--port 62083`
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`

Branch-local measurement:
- branch-local coverage observer started for `62083`
- branch-local audit refreshed once
- branch-local experiment ledger refreshed once
- detached audit refresher process confirmed via `ps`

## Current Runtime Snapshot
Direct API check after launch returned:
- `runtime_status = ok`
- `last_error = ""`
- `board_count = 43`
- sample row provenance uses:
  - `strategy_branch = exp/narr-evidence-preholder-v1`
  - `strategy_experiment_id = exp.narr_evidence_preholder_v1`

Observed provenance nuance:
- hard-pass quant rows carry `adjudicator_mode = fast_prefetch_preholder_still_tradeable_veto`
- near-miss narrative rows may still show lane-local `adjudicator_mode = boundary_only` because that path stamps per-row queue handling state instead of the branch-level env default

Current branch-local strict outcomes right after launch:
- `total_alerts = 2`
- `completed_alerts = 0`
- `pending_alerts = 2`
- `gold_dog_hit_alerts = 0`

## Context Bootstrap Follow-up
Cold-start comparison against `38083` showed this branch had far fewer local `snapshots` / `forward_audits`, which suppressed expected `snapshot_follow_up` and pre-holder follow-up rows.

To repair experiment comparability without polluting formal alert history:
- added tool: `dexscreen/output/bootstrap_preholder_context.py`
- verified by test: `dexscreen/tests/test_bootstrap_preholder_context.py`
- source used: `/home/john/eth/.worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db`
- target used: this branch-local db
- lookback used: `21600` seconds

Bootstrap result on this branch:
- `copied_forward_audits = 813`
- `copied_snapshots = 1100`
- `copied_alerts = 0`
- `seed_row_count = 817`
- `pair_count = 28`

Observed effect after the next live cycle:
- previously-missing `Closed4MaxProfitAI` reappeared as a `snapshot_follow_up` / pre-holder boundary row
- current live board now includes `preholder_row_count = 1`
- sample row:
  - `symbol = Closed4MaxProfitAI`
  - `pre_holder_follow_up_reason = pre_holder_follow_up_holder_confirmed_still_tradeable`
  - `m5_buys = 8`
  - `decision_path = quant_formal->pending_narrative`

## Known Observation Gap
- one-shot `update_live_goal_completion_audit.py` currently reported `audit_refresher_alive=false`
- detached refresher process was separately confirmed alive via `ps`
- treat this as the existing visibility/reporting gap, not a failed refresher start

## Next Use
1. Let `62083` accumulate enough completed formal alerts to compare against `38083` evidence and the pre-holder-focused branches.
2. Watch for still-tradeable pre-holder boundary rows on-board and confirm they now resolve to veto instead of formalization.
3. If this branch improves formal gold ACC without obvious recall damage, promote it as the next primary ACC experiment candidate.
