# Narrative Evidence High-KOL Low-Tape Veto V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an experiment-scoped veto that blocks formal ENTER_100 alerts when `kols >= 3 && m5_change_pct < 30`, then launch it as an isolated live branch.

**Architecture:** Introduce a small formal-veto helper in the narrative adjudication module and apply it inside `enrich_board_with_alert_outcomes(...)` before formal alert emission. Reuse the already-proven shared-source shadow, time-bucket audit, and bootstrap runtime pattern from other experiment branches.

**Tech Stack:** Python, pytest, sqlite, branch-local live monitor runtime

---

### Task 1: Document the experiment

**Files:**
- Create: `docs/superpowers/specs/2026-04-28-narr-evidence-kols-m5-design.md`
- Create: `docs/superpowers/plans/2026-04-28-narr-evidence-kols-m5-v1.md`

- [ ] **Step 1: Write the design doc**
- [ ] **Step 2: Write the implementation plan**
- [ ] **Step 3: Commit the docs**

### Task 2: Add failing tests for the veto

**Files:**
- Modify: `dexscreen/tests/test_live_monitor_narrative_adjudication.py`

- [ ] **Step 1: Add a test proving a hard-pass formal row with `kols >= 3 && m5_change_pct < 30` does not create an ENTER_100 alert**
- [ ] **Step 2: Add a test proving a boundary formal row with the same pattern also stays blocked**
- [ ] **Step 3: Add a control test proving a high-KOL row with `m5_change_pct >= 30` still formalizes when otherwise eligible**
- [ ] **Step 4: Run `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-kols-m5-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py` and verify the new tests fail before implementation**

### Task 3: Implement the minimal formal veto

**Files:**
- Modify: `dexscreen/live_monitor_narrative_adjudication.py`
- Modify: `dexscreen/live_monitor.py`

- [ ] **Step 1: Add a helper that identifies formal rows with `kols >= 3 && m5_change_pct < 30`**
- [ ] **Step 2: Apply the veto inside `enrich_board_with_alert_outcomes(...)` before formal alert emission**
- [ ] **Step 3: Set branch-visible provenance like `decision_path` / `adjudicator_result` for blocked rows**
- [ ] **Step 4: Re-run `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-kols-m5-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py` and verify all tests pass**

### Task 4: Reuse runtime support from proven experiment branches

**Files:**
- Cherry-pick / merge support from existing experiment commits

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
- [ ] **Step 6: Refresh audit/ledger with the correct branch-local API env and record the initial live state**

## Evidence
Latest mainline settled formal review before implementation showed:

- baseline strict formal gold ACC: `22 / 196 = 11.22%`
- target veto cluster: `kols >= 3 && m5_change_pct < 30`
- completed rows removed by this veto: `36`
- gold rows removed by this veto: `0`
- projected formal gold ACC after veto: `22 / 160 = 13.75%`

This outperformed the already-running morning PT + KOL veto in offline settled-formal projection.

## Strategy Scope
Base branch:
- `exp/narr-evidence-v1` @ `86abab5`

New strategy layer:
- if a row is already a formal candidate (`hard_pass` or `boundary_formal`)
- and `kols >= 3`
- and `m5_change_pct < 30`
- then block it before formal alert storage with:
  - `alert_eligible = False`
  - `decision_path = quant_formal->high_kol_low_tape_veto`
  - `adjudicator_result = high_kol_low_tape_veto`

Non-goals for this branch:
- do **not** alter near-miss promotion lanes
- do **not** rewrite the existing fast-prefetch narrative logic
- do **not** combine this branch with the morning PT KOL veto branch
- do **not** mix smart-wallet address persistence work into this branch

## Composition
Branch:
- `exp/narr-evidence-kols-m5-v1`

Commits currently on branch:
- `4445a45 feat: veto high-kol low-tape formals`
- `89fc3d2 feat: add shared-source shadow live monitor mode`
- `9c35fe2 feat: add strict trigger time audit buckets`
- `b62de20 feat: add preholder context bootstrap tool`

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

- `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-kols-m5-v1 pytest -q dexscreen/tests/test_manage_live_monitor_12h.py dexscreen/tests/test_live_monitor_queue_reports.py dexscreen/tests/test_live_monitor_snapshot_locking.py dexscreen/tests/test_live_monitor_sources.py dexscreen/tests/test_gold_hunter_live_monitor_contract.py dexscreen/tests/test_live_monitor_narrative_adjudication.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_bootstrap_preholder_context.py`
- result: `70 passed, 1 warning`

Specific red/green proof added on this branch:
- a hard-pass formal row with `kols >= 3 && m5_change_pct < 30` is vetoed before alert storage
- a boundary formal row with the same pattern is vetoed before entering the narrative queue
- a high-KOL row with stronger tape (`m5_change_pct >= 30`) still formalizes normally

## Live Runtime Intent
- branch-local live API target: `http://127.0.0.1:61083/api/live`
- upstream feed: `http://127.0.0.1:18083/api/live`
- launch env:
  - `DEXSCREEN_UPSTREAM_LIVE_API_URL=http://127.0.0.1:18083/api/live`
  - `DEXSCREEN_STRATEGY_EXPERIMENT_ID=exp.narr_evidence_kols_m5_v1`
  - `DEXSCREEN_STRATEGY_BRANCH=exp/narr-evidence-kols-m5-v1`
  - `DEXSCREEN_ADJUDICATOR_MODE=formal_veto_high_kol_low_tape`
- launch params:
  - `--host 127.0.0.1`
  - `--port 61083`
  - `--scan-interval-sec 40`
  - `--report-concurrency 1`
  - `--auto-enqueue-limit 12`
  - `--board-fast-refresh-interval-sec 20`

## Current Runtime Snapshot
Live branch started successfully on `2026-04-28` with:

- monitor API: `61083`
- branch-local coverage observer: online
- branch-local audit refresher: online
- branch-local audit + experiment ledger: refreshed against `DEXSCREEN_LIVE_API_URL=http://127.0.0.1:61083/api/live`

Current branch-local initial state after bootstrap/startup:

- `alerts = 3`
- `alert_outcomes = 3`
- `forward_audits = 1274`
- `snapshots = 2023`
- `strict total_alerts = 3`
- `strict completed_alerts = 0`
- `strict gold_dog_hit_alerts = 0`
- `strict accuracy_status = insufficient_data`

Observed live provenance examples:

- `SCAM` formal at `2026-04-28T02:48:54-07:00`
  - `strategy_experiment_id = exp.narr_evidence_kols_m5_v1`
  - `adjudicator_mode = formal_veto_high_kol_low_tape`
  - `kols = 0`
  - `m5_change_pct = 31.98`
- `NDOGE` formal at `2026-04-28T02:48:54-07:00`
  - `strategy_experiment_id = exp.narr_evidence_kols_m5_v1`
  - `adjudicator_mode = formal_veto_high_kol_low_tape`
  - `kols = 1`
  - `m5_change_pct = 178.0`
- `NYANDOG` formal at `2026-04-28T02:48:54-07:00`
  - `strategy_experiment_id = exp.narr_evidence_kols_m5_v1`
  - `adjudicator_mode = formal_veto_high_kol_low_tape`
  - `kols = 0`
  - `m5_change_pct = 35.76`

Observed runtime support:

- monitor pid: `558676`
- observer pid: `556845`
- audit refresher pid: `560740`

## Bootstrap Requirement
This branch uses the same recent-context bootstrap pattern as the other evidence experiment lines so that preholder/source-blind/snapshot follow-up context is not undercounted on cold start.

Bootstrap source:
- `/home/john/eth/.worktrees/exp-narr-evidence-v1/dexscreen/output/dexscreen.db`

Bootstrap target:
- `/home/john/eth/.worktrees/exp-narr-evidence-kols-m5-v1/dexscreen/output/dexscreen.db`

Actual bootstrap result on this branch:
- `copied_forward_audits = 1140`
- `copied_snapshots = 1938`
- `copied_alerts = 0`
- `seed_row_count = 1140`
- `pair_count = 44`

## Comparison Intent
This branch should be compared against:

- `38083` evidence baseline
- `64083` morning preholder veto
- `65083` morning KOL veto

The goal is to determine whether a **high-KOL low-tape all-formal veto** improves formal gold ACC more efficiently than the current time-windowed KOL branch while keeping live recall acceptable.
