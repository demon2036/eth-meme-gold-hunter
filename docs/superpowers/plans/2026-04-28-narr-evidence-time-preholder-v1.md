# Narrative Evidence 06-11 PT Preholder Veto V1 Plan

## Goal
Improve formal gold-dog ACC by removing a newly isolated zero-gold time/family cluster from the `exp/narr-evidence-v1` strategy:
- boundary-formal rows with any `pre_holder_follow_up_reason`
- when trigger time falls in `06–11 PT`

This branch keeps the evidence-driven narrative adjudication frame, but overrides allow-style boundary decisions to veto during the weakest current PT bucket for pre-holder follow-up formals.

## Evidence
Current root-db strict formal review before implementation showed:
- `06–11 PT` completed formals: `40`
- `06–11 PT` gold hits: `1`
- `06–11 PT` formal gold ACC: `2.5%`
- among those, rows carrying `pre_holder_follow_up_reason`: `13 completed / 0 gold`

This made `06–11 PT + pre_holder_follow_up_reason` the narrowest currently-measured zero-gold cluster that can be targeted without changing hard-pass quant rows.

## Strategy Scope
Base branch:
- `exp/narr-evidence-v1` @ `86abab5`

New strategy layer:
- if a boundary-formal row has any `pre_holder_follow_up_reason`
- and its trigger time resolves to `06–11 PT`
- then any allow-style narrative adjudication outcome is overridden to
  - `decision = VETO_FORMAL`
  - `adjudicator_result = pt_06_11_preholder_veto`

Non-goals for this branch:
- do **not** change hard-pass quant formals
- do **not** hard-gate all `06–11 PT` formals
- do **not** modify promotable near-miss behavior outside the existing evidence frame
- do **not** widen this to non-preholder rows yet

## Composition
Branch:
- `exp/narr-evidence-time-preholder-v1`

Commits currently on branch:
- `e6877d4 feat: veto 06-11 PT preholder boundary rows`
- `d3d557c feat: add shared-source shadow live monitor mode`
- `5e19dac feat: add strict trigger time audit buckets`
- `bab0dac feat: add preholder context bootstrap tool`

Key touched files:
- `dexscreen/live_monitor.py`
- `dexscreen/live_monitor_narrative_adjudication.py`
- `dexscreen/output/update_live_goal_completion_audit.py`
- `dexscreen/output/bootstrap_preholder_context.py`
- `dexscreen/tests/test_live_monitor_narrative_adjudication.py`
- `dexscreen/tests/test_live_goal_completion_audit.py`
- `dexscreen/tests/test_bootstrap_preholder_context.py`

## Verification
Targeted evidence runtime bundle passed on this branch:
- `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-time-preholder-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_narrative_adjudication.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_bootstrap_preholder_context.py`
- result: `69 passed, 1 warning`

Specific red/green proof added on this branch:
- morning PT preholder boundary rows are vetoed even when fast-prefetch returns `ENTER_SMALL`
- the same preholder shape outside `06–11 PT` keeps the original `fast_prefetch_allow` path

## Live Runtime Intent
- branch-local live API target: `http://127.0.0.1:64083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_evidence_time_preholder_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-evidence-time-preholder-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_pt_06_11_preholder_veto`
- launch params:
  - `--host 127.0.0.1`
  - `--port 64083`
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`

## Current Runtime Snapshot
Live branch started successfully on `2026-04-28` with:
- monitor API: `64083`
- branch-local coverage observer: online
- branch-local audit refresher: online
- branch-local audit + experiment ledger: refreshed against `DEXSCREEN_LIVE_API_URL=http://127.0.0.1:64083/api/live`

Current branch-local strict state right after startup:
- `total_alerts = 2`
- `completed_alerts = 0`
- `pending_alerts = 2`
- `gold_dog_hit_alerts = 0`
- `gold_dog_hit_rate_pct = 0.0`

Observed live provenance examples:
- `NYANDOG` hard-pass formal row carries
  - `strategy_branch = exp/narr-evidence-time-preholder-v1`
  - `strategy_experiment_id = exp.narr_evidence_time_preholder_v1`
  - `adjudicator_mode = fast_prefetch_pt_06_11_preholder_veto`
- active boundary/preholder board rows are being routed through the branch-local adjudication queue before formalization

## Bootstrap Requirement
Like the earlier preholder shadow branches, this branch needs recent preholder seed context copied from evidence to avoid undercounting `snapshot_follow_up` / `pre_holder_follow_up` rows on cold start.

Planned bootstrap source:
- `/home/john/eth/.worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db`

Planned target:
- this branch-local db at `/home/john/eth/.worktrees/exp-narr-evidence-time-preholder-v1/dexscreen/output/dexscreen.db`

Actual bootstrap result on this branch:
- `copied_forward_audits = 988`
- `copied_snapshots = 1485`
- `copied_alerts = 0`
- `seed_row_count = 988`
- `pair_count = 33`

## Comparison Intent
This branch should be compared against:
- `38083` evidence baseline
- `62083` narrow still-tradeable preholder veto
- `63083` broader low-tape preholder veto

The goal is to determine whether a **time-windowed preholder veto** improves formal gold ACC with less recall damage than the always-on preholder veto variants.
