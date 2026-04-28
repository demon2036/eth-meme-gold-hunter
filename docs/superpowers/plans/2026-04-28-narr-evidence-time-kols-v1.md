# Narrative Evidence 06-11 PT KOL Veto V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a narrow `06–11 PT && kols > 0` veto override for boundary-formal evidence rows, then launch it as an isolated live experiment branch.

**Architecture:** Reuse the existing evidence adjudication flow, then apply a small post-decision veto override in the narrative adjudication module. Reuse the already-proven shared-source shadow, branch-local audit, and bootstrap runtime pattern so the new branch can compare fairly against live evidence.

**Tech Stack:** Python, pytest, sqlite, branch-local live monitor runtime

---

### Task 1: Document the experiment

**Files:**
- Create: `docs/superpowers/specs/2026-04-28-narr-evidence-time-kols-design.md`
- Create: `docs/superpowers/plans/2026-04-28-narr-evidence-time-kols-v1.md`

- [ ] **Step 1: Write the design doc**
- [ ] **Step 2: Write the implementation plan**
- [ ] **Step 3: Commit the docs**

### Task 2: Add failing tests for the veto override

**Files:**
- Modify: `dexscreen/tests/test_live_monitor_narrative_adjudication.py`

- [ ] **Step 1: Add a test where a morning PT boundary row with `kols > 0` is allowed by fast-prefetch but must end as `VETO_FORMAL`**
- [ ] **Step 2: Add a control test where the same row outside the morning PT window stays `ALLOW_FORMAL`**
- [ ] **Step 3: Add a control test where a morning PT boundary row with `kols == 0` stays `ALLOW_FORMAL`**
- [ ] **Step 4: Run `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-time-kols-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py` and verify the new tests fail for the missing override**

### Task 3: Implement the minimal veto logic

**Files:**
- Modify: `dexscreen/live_monitor_narrative_adjudication.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Add trigger-time parsing and a helper that identifies `06–11 PT && kols > 0` boundary rows**
- [ ] **Step 2: Add a post-adjudication override that changes allow-style boundary decisions to `pt_06_11_kols_veto`**
- [ ] **Step 3: Call the override from the live adjudication flow**
- [ ] **Step 4: Re-run `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-time-kols-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py` and verify the new tests pass**

### Task 4: Reuse runtime support from proven experiment branches

**Files:**
- Modify: `dexscreen/output/update_live_goal_completion_audit.py`
- Modify: `dexscreen/tests/test_live_goal_completion_audit.py`
- Create or modify as needed through cherry-picks: shared-source shadow mode and preholder bootstrap support

- [ ] **Step 1: Cherry-pick the shared-source shadow support commit**
- [ ] **Step 2: Cherry-pick the strict trigger time audit bucket commit**
- [ ] **Step 3: Cherry-pick the bootstrap preholder context helper commit**
- [ ] **Step 4: Resolve conflicts while preserving this branch’s experiment attribution**

### Task 5: Verify and launch the live branch

**Files:**
- Update runtime docs if launch details change

- [ ] **Step 1: Run the targeted verification bundle for live monitor, adjudication, audit, and bootstrap paths**
- [ ] **Step 2: Commit the strategy implementation**
- [ ] **Step 3: Bootstrap recent context into the branch-local database**
- [ ] **Step 4: Start the branch-local live monitor on a new port with branch attribution env**
- [ ] **Step 5: Start the coverage observer and branch-local audit refresher against the branch’s own API**
- [ ] **Step 6: Refresh audit/ledger with the correct `DEXSCREEN_LIVE_API_URL` override and record the initial live state**

## Evidence
Settled formal review before implementation showed:

- baseline strict formal gold ACC: `21 / 184 = 11.41%`
- target veto cluster: `06–11 PT && kols > 0`
- completed rows removed by this veto: `34`
- gold rows removed by this veto: `0`
- projected formal gold ACC after veto: `21 / 150 = 14.0%`

This made morning PT + KOL-bearing boundary rows the strongest currently-isolated zero-gold formal cluster.

## Strategy Scope
Base branch:
- `exp/narr-evidence-v1` @ `86abab5`

New strategy layer:
- if a row is a `BOUNDARY_FORMAL_CLASS` candidate
- and its trigger time resolves to `06–11 PT`
- and `kols > 0`
- then any allow-style boundary-formal adjudication outcome is overridden to
  - `decision = VETO_FORMAL`
  - `adjudicator_result = pt_06_11_kols_veto`

Non-goals for this branch:
- do **not** change hard-pass quant formals
- do **not** hard-gate all `06–11 PT` formals
- do **not** penalize KOL-bearing rows outside the weakest PT bucket
- do **not** mix smart-wallet identity persistence changes into this branch

## Composition
Branch:
- `exp/narr-evidence-time-kols-v1`

Commits currently on branch:
- `5839497 feat: veto 06-11 PT kols boundary rows`
- `793f709 feat: add shared-source shadow live monitor mode`
- `fcefa72 feat: add strict trigger time audit buckets`
- `1448a01 feat: add preholder context bootstrap tool`

Key touched files:
- `dexscreen/live_monitor.py`
- `dexscreen/live_monitor_narrative_adjudication.py`
- `dexscreen/output/update_live_goal_completion_audit.py`
- `dexscreen/output/bootstrap_preholder_context.py`
- `dexscreen/tests/test_live_monitor_narrative_adjudication.py`
- `dexscreen/tests/test_live_goal_completion_audit.py`
- `dexscreen/tests/test_bootstrap_preholder_context.py`

## Verification
Targeted runtime bundle passed on this branch:

- `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-time-kols-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_narrative_adjudication.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_bootstrap_preholder_context.py`
- result: `70 passed, 1 warning`

Specific red/green proof added on this branch:
- morning PT boundary rows with `kols > 0` are vetoed even when fast-prefetch returns `ENTER_SMALL`
- the same shape outside `06–11 PT` keeps the original allow path
- the same morning PT shape with `kols == 0` keeps the original allow path

## Live Runtime Intent
- branch-local live API target: `http://127.0.0.1:65083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_evidence_time_kols_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-evidence-time-kols-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=fast_prefetch_pt_06_11_kols_veto`
- launch params:
  - `--host 127.0.0.1`
  - `--port 65083`
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`

## Current Runtime Snapshot
Live branch started successfully on `2026-04-28` with:

- monitor API: `65083`
- branch-local coverage observer: online
- branch-local audit refresher: online
- branch-local audit + experiment ledger: refreshed against `DEXSCREEN_LIVE_API_URL=http://127.0.0.1:65083/api/live`

Current branch-local initial state after bootstrap/startup:

- `alerts = 0`
- `alert_outcomes = 0`
- `forward_audits = 1242`
- `snapshots = 1808`
- `strict total_alerts = 0`
- `strict completed_alerts = 0`
- `strict gold_dog_hit_alerts = 0`
- `strict accuracy_status = insufficient_data`

Observed runtime support:

- monitor pid: `502464`
- observer pid: `505001`
- audit refresher pid: `507884`

## Bootstrap Requirement
This branch uses the same recent-context bootstrap pattern as the preholder evidence experiments so that follow-up context is not undercounted on cold start.

Bootstrap source:
- `/home/john/eth/.worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db`

Bootstrap target:
- `/home/john/eth/.worktrees/exp-narr-evidence-time-kols-v1/dexscreen/output/dexscreen.db`

Actual bootstrap result on this branch:
- `copied_forward_audits = 1052`
- `copied_snapshots = 1705`
- `copied_alerts = 0`
- `seed_row_count = 1052`
- `pair_count = 36`

## Comparison Intent
This branch should be compared against:

- `38083` evidence baseline
- `64083` morning preholder veto
- `62083` narrow still-tradeable preholder veto
- `63083` broader low-tape preholder veto

The goal is to determine whether a **time-windowed KOL veto** improves formal gold ACC more efficiently than the current preholder-only morning veto, while keeping live gold recall acceptable.
