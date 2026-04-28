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
