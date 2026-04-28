# Narrative Adjudication Ratchet V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bootstrap an experiment-ready repository, add structured alert provenance, ship a non-blocking boundary-only narrative adjudicator, and generate experiment ledgers that attribute formal alerts to the exact strategy and experiment path that produced them.

**Architecture:** Keep `dexscreen/live_monitor.py` as the orchestration surface, but split new logic into focused helpers: repository/bootstrap work in the repo root, narrative adjudication helpers in a dedicated live-monitor module, provenance construction in a shared helper path, and experiment ledger generation in a separate output script. Formal alerts remain quant-first, while boundary rows route through an asynchronous adjudication worker before the alert is recorded.

**Tech Stack:** Python, SQLite, pytest, git/worktrees, existing `dexscreen.live_monitor`, `dexscreen.store.DexscreenStore`, `dexscreen/output/*` scripts, Codex CLI, and local live-monitor runtime.

---

### Task 1: Bootstrap the local experiment repository and isolated workspace workflow

**Files:**
- Create: `/home/john/eth/.gitignore`
- Runtime: `/home/john/eth/.git/`
- Runtime: `/home/john/eth/.worktrees/`
- Verify: repository root commands from `/home/john/eth`

- [x] **Step 1: Create a minimal `.gitignore`** that ignores runtime noise required for this project (`node_modules/`, `.pytest_cache/`, `.idea/`, `data/`, runtime `dexscreen/output/*.json`, `*.jsonl`, `*.db`, generated report directories, and `.worktrees/`).
- [x] **Step 2: Initialize the repository with a non-main default branch** using `git init -b mainline/quant-baseline` from `/home/john/eth`.
- [x] **Step 3: Stage and commit the repository bootstrap** with only the intended tracked project files plus `.gitignore`.
- [x] **Step 4: Verify `.worktrees/` is ignored** with `git check-ignore -q .worktrees`.
- [x] **Step 5: Create a dedicated worktree branch** using `.worktrees/exp-narr-boundary-v1` and branch name `exp/narr-boundary-v1`.
- [x] **Step 6: Run the baseline targeted test suite in the worktree** to confirm the branch starts clean.

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_live_monitor_preholder_promotion.py dexscreen/tests/test_live_monitor_snapshot_gold_follow_up.py dexscreen/tests/test_live_monitor_late_pre100_live_context_follow_up.py dexscreen/tests/test_live_monitor_outcomes.py`
Expected: PASS on the existing baseline before feature changes begin.

### Task 2: Add structured experiment provenance for alerts, audits, and live payloads

**Files:**
- Modify: `/home/john/eth/dexscreen/live_monitor.py`
- Modify: `/home/john/eth/dexscreen/store.py`
- Modify: `/home/john/eth/dexscreen/output/update_live_goal_completion_audit.py`
- Test: `/home/john/eth/dexscreen/tests/test_live_monitor_outcomes.py`
- Test: `/home/john/eth/dexscreen/tests/test_live_goal_completion_audit.py`

- [x] **Step 1: Write failing tests** covering formal-alert payload provenance, forward-audit provenance, and audit grouping visibility for experiment-specific labels.
- [x] **Step 2: Run the targeted tests and confirm they fail** because the current payloads do not yet include experiment/adjudicator provenance.
- [x] **Step 3: Add a shared provenance helper path** in `live_monitor.py` that derives fields such as `strategy_experiment_id`, `strategy_branch`, `adjudicator_mode`, `decision_path`, `adjudicator_result`, `adjudicator_failure_reason`, and `candidate_class`.
- [x] **Step 4: Persist those provenance fields into formal alert payloads and forward-audit payloads** without breaking existing outcome refresh logic.
- [x] **Step 5: Extend audit/reporting helpers** so generated summaries can group or at least surface the new provenance fields for later attribution.
- [x] **Step 6: Re-run the targeted tests and confirm they pass.**

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_live_monitor_outcomes.py dexscreen/tests/test_live_goal_completion_audit.py -q`
Expected: PASS with provenance fields visible in persisted payloads and audit summaries.

### Task 3: Add lightweight candidate classification and asynchronous adjudication scaffolding

**Files:**
- Create: `/home/john/eth/dexscreen/live_monitor_narrative_adjudication.py`
- Modify: `/home/john/eth/dexscreen/live_monitor.py`
- Test: `/home/john/eth/dexscreen/tests/test_live_monitor_narrative_adjudication.py`

- [ ] **Step 1: Write failing tests** for candidate classification (`hard_pass`, `boundary_formal`, `promotable_near_miss`, `hard_reject`), async adjudication-state storage, and timeout-safe default outcomes.
- [ ] **Step 2: Run the targeted tests and confirm they fail** because no lightweight adjudication module or candidate classifier exists yet.
- [ ] **Step 3: Create `live_monitor_narrative_adjudication.py`** with focused helpers for candidate classification, structured decision parsing, adjudication state objects, and timeout/failure enumerations.
- [ ] **Step 4: Add an adjudication queue + worker path to `live_monitor.py`** that uses a lightweight structured decision flow and never blocks `_scan_loop()` / `_finish_scan_cycle()`.
- [ ] **Step 5: Reuse `prefetch_x_ca_evidence(...)` as the evidence seed** and implement strict boundary-only mode defaults (`allow-with-timeout` for boundary-formal, `no-promote` for promotable near-miss).
- [x] **Step 6: Re-run the targeted tests and confirm they pass.**

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py`
Expected: PASS with explicit coverage for class routing, async state transitions, and timeout defaults.

### Task 4: Insert the boundary-only adjudication gate before formal alert recording

**Files:**
- Modify: `/home/john/eth/dexscreen/live_monitor.py`
- Test: `/home/john/eth/dexscreen/tests/test_live_monitor_narrative_adjudication.py`
- Test: `/home/john/eth/dexscreen/tests/test_live_monitor_outcomes.py`

- [ ] **Step 1: Write failing tests** proving that hard-pass quant rows still record immediately, boundary-formal rows can be vetoed/allowed, and promotable near-miss rows only formalize after explicit promote decisions.
- [ ] **Step 2: Run the targeted tests and confirm they fail** because current code records formal alerts immediately after `row_is_formal_alert_eligible(...)` without an adjudication checkpoint.
- [ ] **Step 3: Insert the adjudication checkpoint** after promotions and before `store.record_alert(...)`, while preserving current quant behavior for hard-pass rows.
- [ ] **Step 4: Ensure formal alert recording remains single-source-of-truth** and preserves cooldown logic, outcome refresh, and snapshot persistence.
- [ ] **Step 5: Re-run the targeted tests and confirm they pass.**

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_live_monitor_narrative_adjudication.py dexscreen/tests/test_live_monitor_outcomes.py`
Expected: PASS with boundary-only behavior enforced and hard-pass rows unaffected.

### Task 5: Add experiment ledger generation and gate/experiment attribution outputs

**Files:**
- Create: `/home/john/eth/dexscreen/output/update_experiment_ledger.py`
- Modify: `/home/john/eth/dexscreen/output/update_live_goal_completion_audit.py`
- Test: `/home/john/eth/dexscreen/tests/test_experiment_ledger.py`

- [ ] **Step 1: Write failing tests** for an experiment ledger that aggregates `strict_outcomes`, recall/counterfactual metrics, and by-gate/by-experiment attribution from persisted alert payloads.
- [ ] **Step 2: Run the targeted tests and confirm they fail** because no experiment ledger generator exists today.
- [ ] **Step 3: Implement `update_experiment_ledger.py`** to emit a JSON ledger summarizing formal gold ACC, recall, queue/latency counters (when available), and by-gate/by-experiment attribution.
- [ ] **Step 4: Extend the goal-completion audit output path** to surface the new experiment-level view so future branch comparisons share one evidence format.
- [ ] **Step 5: Re-run the targeted tests and confirm they pass.**

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_experiment_ledger.py dexscreen/tests/test_live_goal_completion_audit.py`
Expected: PASS with experiment-ledger JSON and attribution grouping visible.

### Task 6: Run end-to-end verification, restart live monitor, and capture the first experiment baseline

**Files:**
- Runtime/Data: `/home/john/eth/dexscreen/output/live_state.json`
- Runtime/Data: `/home/john/eth/dexscreen/output/live_goal_completion_audit.json`
- Runtime/Data: `/home/john/eth/dexscreen/output/experiment_ledger.json`
- Runtime/Data: `/home/john/eth/dexscreen/output/live_coverage_observer_12h.jsonl`

- [ ] **Step 1: Run the focused regression bundle** covering promotions, outcomes, narrative adjudication, and audit/ledger outputs.
- [ ] **Step 2: Restart the live monitor** with the new boundary-only experiment enabled.
- [ ] **Step 3: Refresh the goal-completion audit and experiment ledger** so there is a concrete experiment baseline on disk.
- [ ] **Step 4: Verify the live API / files expose the new provenance and experiment outputs** and record the starting ACC/recall baseline for `exp/narr-boundary-v1`.

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 pytest -q dexscreen/tests/test_live_monitor_preholder_promotion.py dexscreen/tests/test_live_monitor_snapshot_gold_follow_up.py dexscreen/tests/test_live_monitor_late_pre100_live_context_follow_up.py dexscreen/tests/test_live_monitor_outcomes.py dexscreen/tests/test_live_monitor_narrative_adjudication.py dexscreen/tests/test_live_goal_completion_audit.py dexscreen/tests/test_experiment_ledger.py`
Expected: PASS

Run: `python /home/john/eth/.worktrees/exp-narr-boundary-v1/dexscreen/output/manage_live_monitor_12h.py restart`
Expected: live monitor restarted successfully.

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 python /home/john/eth/.worktrees/exp-narr-boundary-v1/dexscreen/output/update_live_goal_completion_audit.py`
Expected: refreshed audit JSON with the new experiment and provenance data.

Run: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-boundary-v1 python /home/john/eth/.worktrees/exp-narr-boundary-v1/dexscreen/output/update_experiment_ledger.py`
Expected: experiment ledger JSON written successfully.
