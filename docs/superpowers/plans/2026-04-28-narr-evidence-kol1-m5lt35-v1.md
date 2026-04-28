# Narrative Evidence Any-KOL Low-Tape Veto V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Launch an isolated live experiment that blocks formal ENTER_100 alerts when `kols >= 1 && m5_change_pct < 35`, then compare it against evidence and existing veto branches.

**Architecture:** Expand the existing formal-veto helper to a broader any-KOL low-tape condition and preserve experiment-specific provenance at the formal convergence point. Reuse the already proven shared-source shadow, audit, and bootstrap runtime support from the earlier evidence branches.

**Tech Stack:** Python, pytest, sqlite, branch-local live monitor runtime

---

### Task 1: Redefine the veto and tests
- [ ] Update narrative adjudication tests to require veto at `kols = 1, m5 = 34`
- [ ] Keep control coverage for `kols = 0` and `m5 = 35`
- [ ] Run targeted red/green pytest for adjudication logic

### Task 2: Implement the broader formal veto
- [ ] Update the formal-veto helper to `kols >= 1 && m5_change_pct < 35`
- [ ] Rename provenance fields to this branch’s own veto identifiers
- [ ] Re-run targeted adjudication tests

### Task 3: Verify the runtime bundle
- [ ] Run the live monitor / audit / bootstrap bundle
- [ ] Confirm the branch still passes runtime support tests

### Task 4: Launch the isolated live branch
- [ ] Bootstrap recent context into the branch-local database
- [ ] Start the branch-local live monitor on a new port
- [ ] Start the coverage observer and audit refresher
- [ ] Refresh audit / experiment ledger against the branch-local API

### Task 5: Compare live results
- [ ] Add the new branch to the strategy dashboard
- [ ] Compare completed ACC and pending queue quality against `evidence`, `time_preholder`, `time_kols`, and the earlier KOL veto line

## Evidence
- settled baseline completed formal alerts: `192`
- settled baseline gold hits: `23`
- settled baseline ACC: `11.98%`
- target veto cluster: `kols >= 1 && m5_change_pct < 35`
- completed rows removed: `57`
- gold rows removed: `0`
- projected settled ACC: `17.04%`

## Strategy Scope
- formal candidates only
- veto condition: `kols >= 1 && m5_change_pct < 35`
- veto provenance:
  - `decision_path = quant_formal->kol_low_tape_veto`
  - `adjudicator_result = kol_low_tape_veto`
  - `adjudicator_mode = formal_veto_kol_low_tape`

## Non-Goals
- do **not** alter near-miss promotion logic
- do **not** mix this with time-window veto logic
- do **not** mix smart-wallet address persistence work into this branch
