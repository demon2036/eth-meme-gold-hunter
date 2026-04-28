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
