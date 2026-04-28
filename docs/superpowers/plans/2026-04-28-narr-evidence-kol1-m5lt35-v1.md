# Narrative Evidence Any-KOL Low-Tape Veto V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Launch an isolated live experiment that blocks formal ENTER_100 alerts when `kols >= 1 && m5_change_pct < 35`, then compare it against evidence and existing veto branches.

**Architecture:** Expand the existing formal-veto helper to a broader any-KOL low-tape condition and preserve experiment-specific provenance at the formal convergence point. Reuse the already proven shared-source shadow, audit, and bootstrap runtime support from the earlier evidence branches.

**Tech Stack:** Python, pytest, sqlite, branch-local live monitor runtime

---

### Task 1: Redefine the veto and tests
- [x] Update narrative adjudication tests to require veto at `kols = 1, m5 = 34`
- [x] Keep control coverage for `kols = 0` and `m5 = 35`
- [x] Run targeted red/green pytest for adjudication logic

### Task 2: Implement the broader formal veto
- [x] Update the formal-veto helper to `kols >= 1 && m5_change_pct < 35`
- [x] Rename provenance fields to this branch’s own veto identifiers
- [x] Re-run targeted adjudication tests

### Task 3: Verify the runtime bundle
- [x] Run the live monitor / audit / bootstrap bundle
- [x] Confirm the branch still passes runtime support tests

### Task 4: Launch the isolated live branch
- [x] Bootstrap recent context into the branch-local database
- [x] Start the branch-local live monitor on a new port
- [x] Start the coverage observer and audit refresher
- [x] Refresh audit / experiment ledger against the branch-local API

### Task 5: Compare live results
- [x] Add the new branch to the strategy dashboard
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


## Execution Notes — 2026-04-28 live launch

- Branch commit launched: `a1b2d83 feat: launch any-kol low-tape veto experiment`
- Additional dashboard commit: `f6be699 feat: add kol1 low-tape experiment to dashboard`
- Runtime verification bundle passed from repo root with worktree code loaded:
  - `71 passed, 1 warning`
  - command used: `PYTHONPATH=/home/john/eth/.worktrees/exp-narr-evidence-kol1-m5lt35-v1 pytest -q ...test_manage_live_monitor_12h.py ... test_bootstrap_preholder_context.py`
- Branch-local DB bootstrap copied:
  - `forward_audits`: `1614`
  - `snapshots`: `2995`
- Live branch launched on `http://127.0.0.1:60883/api/live`
- Dashboard now shows strategy id `kol1_m5lt35` alongside `baseline`, `evidence`, `kols_m5`, `time_preholder`, and `time_kols`
- First observed live status after launch:
  - `runtime_status=ok`
  - `live_board_count≈46`
  - first formal alerts present and independently attributed to `exp.narr_evidence_kol1_m5lt35_v1`
- Shared upstream maintenance performed separately on root `dexscreen/output/dexscreen.db`:
  - pruned snapshots older than 12h
  - reclaimed root live DB from `546.28 MB` to `235.83 MB`
  - verified both `18083` and `60883` returned to `runtime_status=ok` after maintenance
