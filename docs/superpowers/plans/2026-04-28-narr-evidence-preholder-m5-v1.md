# Narrative Evidence Preholder Low-Tape Veto V1 Plan

## Goal
Improve formal gold-dog ACC by removing a broader but still sharply negative pre-holder follow-up family from the `exp/narr-evidence-v1` strategy:
- any boundary-formal row with `pre_holder_follow_up_reason` present
- and `m5_buys < 5`

This branch keeps evidence-driven narrative adjudication, but vetoes low-tape pre-holder follow-up rows even when fast prefetch returns an allow-style narrative result.

## Evidence
Recent local root-db review before implementation showed:
- last 24h settled formal alerts: `107`
- all `PRE_HOLDER_FOLLOW_UP` formals: `38 total / 35 bad / 3 gold`
- pre-holder follow-up rows with `m5_buys < 5`: `19 total / 19 bad / 0 gold`
- those rows included multiple shapes, not only the still-tradeable subreason

This made low-tape pre-holder follow-up the strongest broader zero-gold cluster worth a parallel veto experiment.

## Strategy Scope
Base branch:
- `exp/narr-evidence-v1` @ `86abab5`

New strategy layer:
- if a boundary-formal row has any `pre_holder_follow_up_reason`
- and `m5_buys < 5`
- then any allow-style narrative adjudication outcome is overridden to
  - `decision = VETO_FORMAL`
  - `adjudicator_result = preholder_low_tape_veto`

Non-goals for this branch:
- do **not** change hard-pass quant formals
- do **not** require the stricter still-tradeable-only reason from the narrower `62083` branch
- do **not** add late-nearmiss skip here; keep this experiment isolated to pre-holder low-tape behavior

## Composition
Branch:
- `exp/narr-evidence-preholder-m5-v1`

Commits:
- `c6847ea feat: veto low-tape preholder boundary rows`
- `4bebd89 feat: add shared-source shadow live monitor mode`

Key touched files:
- `dexscreen/live_monitor.py`
- `dexscreen/live_monitor_narrative_adjudication.py`
- `dexscreen/tests/test_live_monitor_narrative_adjudication.py`

## Verification
Red/green proof:
- added failing test proving a low-tape pre-holder boundary row (`m5_buys = 4`) was previously allowed when fast prefetch returned `ENTER_SMALL`
- after the patch, that same test passes and the row is vetoed with `preholder_low_tape_veto`

Targeted bundle passed on this branch:
- `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-preholder-m5-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_narrative_adjudication.py`
- result: `45 passed, 1 warning`

## Live Runtime
- branch: `exp/narr-evidence-preholder-m5-v1`
- live API: `http://127.0.0.1:63083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env used:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_evidence_preholder_m5_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-evidence-preholder-m5-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_preholder_low_tape_veto`
- launch params:
  - `--host 127.0.0.1`
  - `--port 63083`
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`

Branch-local measurement:
- branch-local coverage observer started for `63083`
- branch-local audit refreshed once
- branch-local experiment ledger refreshed once
- detached audit refresher process started

## Current Runtime Snapshot
Direct API check after launch returned:
- `runtime_status = ok`
- `last_error = ""`
- `board_count = 42`
- sample row provenance uses:
  - `strategy_branch = exp/narr-evidence-preholder-m5-v1`
  - `strategy_experiment_id = exp.narr_evidence_preholder_m5_v1`

Current live board check:
- `preholder_row_count = 0`
- so the veto is online but has not yet been exercised by an active pre-holder follow-up row in the current market slice

## Context Bootstrap Follow-up
Cold-start comparison against `38083` showed this branch was missing recent pre-holder seed context, especially `forward_audits(action=PRE_HOLDER_GOLD_WATCH)` and the related `snapshots` needed for `snapshot_follow_up` reconstruction.

To repair experiment comparability without importing formal `ENTER_100` history:
- cherry-picked tool: `dexscreen/output/bootstrap_preholder_context.py`
- verified by test: `dexscreen/tests/test_bootstrap_preholder_context.py`
- source used: `/home/john/eth/.worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db`
- target used: this branch-local db
- lookback used: `21600` seconds

Bootstrap result on this branch:
- `copied_forward_audits = 817`
- `copied_snapshots = 1104`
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
- detached refresher process was separately started and can be confirmed via `ps`
- treat this as the existing visibility/reporting gap, not a failed refresher start

## Comparison Intent
This branch is intentionally paired with:
- `exp/narr-evidence-preholder-v1` on `62083` (narrow still-tradeable veto)

The goal of running both is to compare:
1. narrower veto precision gain vs broader veto precision gain
2. whether broader low-tape veto harms recall more than the narrow still-tradeable veto

## Next Use
1. Let `63083` accumulate completed formal alerts and compare against `62083` and `38083`.
2. Watch for the first active pre-holder follow-up rows and confirm low-tape rows now resolve to veto.
3. If this broader rule improves formal gold ACC without outsized recall loss, promote it as the next stronger ACC candidate.
