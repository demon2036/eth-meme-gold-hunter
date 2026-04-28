# Live Alert 6h Outcomes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist live formal-alert 6h outcomes alongside existing 1h outcomes and keep h6 market data in live snapshots so every ENTER_100 alert can be evaluated without overwriting 1h accuracy.

**Architecture:** Extend the existing `DexscreenStore` alert outcome row with explicit 6h columns instead of reusing the current 1h columns for multiple windows. Live monitor will continue refreshing 1h exactly as before, then refresh 6h into the new columns and expose them on board rows. Snapshot persistence will add an optional h6 price-change column while preserving existing callers.

**Tech Stack:** Python, SQLite, pytest, existing `dexscreen.store.DexscreenStore` and `dexscreen.live_monitor`.

---

### Task 1: Snapshot h6 data

**Files:**
- Modify: `dexscreen/store.py`
- Modify: `dexscreen/live_monitor.py`
- Test: `dexscreen/tests/test_store.py`
- Test: `dexscreen/tests/test_live_monitor.py`

- [ ] **Step 1: Write failing tests** checking `insert_snapshot(... price_change_h6_pct=...)` stores h6 and live board snapshot passes `h6_change_pct`.
- [ ] **Step 2: Run targeted tests and confirm they fail** because the column/argument is missing.
- [ ] **Step 3: Add `price_change_h6_pct` column, optional keyword argument, insert binding, and live monitor extraction.**
- [ ] **Step 4: Re-run targeted tests and confirm pass.**

### Task 2: Persist 6h formal-alert outcomes

**Files:**
- Modify: `dexscreen/store.py`
- Modify: `dexscreen/live_monitor.py`
- Test: `dexscreen/tests/test_store.py`
- Test: `dexscreen/tests/test_live_monitor.py`

- [ ] **Step 1: Write failing tests** for `refresh_alert_outcome_6h` preserving existing 1h row and producing `pending_6h`/`hit_100` with holder-based gold dog status.
- [ ] **Step 2: Run targeted tests and confirm they fail** because 6h columns/method/board fields do not exist.
- [ ] **Step 3: Add 6h columns and minimal method that updates only 6h fields.**
- [ ] **Step 4: Have live monitor call the 6h refresher after the existing 1h refresh and expose `alert_*_6h` fields.**
- [ ] **Step 5: Re-run targeted tests and full dexscreen tests.**

### Task 3: Restart and verify live process

**Files:**
- Runtime: `dexscreen/output/live_monitor_12h.pid`, `dexscreen/output/live_monitor_12h.log`, `dexscreen/output/dexscreen.db`

- [ ] **Step 1: Stop old live monitor PID.**
- [ ] **Step 2: Restart with the same config/port/interval.**
- [ ] **Step 3: Query `/api/live` and SQLite to confirm `scan_interval_sec=60`, strict formal alerts only record `ENTER_100`, and 6h fields exist.**
