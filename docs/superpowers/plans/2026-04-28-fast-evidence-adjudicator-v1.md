> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:using-git-worktrees before implementation and superpowers:executing-plans to drive this plan task-by-task.

# 2026-04-28 Fast Evidence Adjudicator V1 Plan

## Goal

Improve formal-alert precision on the narrative evidence line by tightening fast prefetch adjudication around boundary samples:

- reject `self_launch/baseline_only` / launch-plumbing-only “narratives”,
- stop soft-allowing partial evidence without strong secondary quant support,
- keep clear `narrative_driver + trusted CA distribution` paths promotable/allowable.

## Task 1: Lock the intended behavior with tests

- [ ] **Step 1: Add a failing test** proving a promotable near-miss does **not** promote when the parsed narrative is only launch plumbing / baseline-only.
- [ ] **Step 2: Add a failing test** proving a boundary-formal row with only partial evidence and weak secondary quant support is vetoed instead of soft-allowed.
- [ ] **Step 3: Add a failing test** proving a boundary-formal row with partial evidence but strong secondary support (wallet / KOL / strong tape) remains allowable via the soft-allow path.
- [ ] **Step 4: Run the targeted adjudication tests and confirm RED** on the new expectations.

## Task 2: Implement the fast evidence scoring ratchet

- [ ] **Step 1: Add explicit baseline-only / launch-plumbing text detection** so fake “narratives” do not count as real catalysts.
- [ ] **Step 2: Add prefetch evidence helpers** that distinguish trusted distribution from weak / rejected / post-T0-only artifacts.
- [ ] **Step 3: Add secondary quant support helpers** using signals already on the live row (`smart_wallet_count`, `kols`, `kol_hold_count`, tape strength, liquidity).
- [ ] **Step 4: Update `fast_prefetch_decision_for_candidate_class(...)`** so partial evidence no longer auto-soft-allows unless strong secondary support is present.
- [ ] **Step 5: Thread the new row-aware adjudication inputs through the live monitor worker path** without changing hard-pass or timeout behavior for unrelated cases.

## Task 3: Verify, document, and checkpoint

- [ ] **Step 1: Re-run the targeted adjudication suite and confirm GREEN.**
- [ ] **Step 2: Run the broader live-monitor regression bundle** touching adjudication + queue/report paths.
- [ ] **Step 3: Write a short design note / outcome note** capturing the new fast-evidence ratchet and why it should improve ACC.
- [ ] **Step 4: Commit the experiment branch once tests are green.**
