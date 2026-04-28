# Snapshot Holder Count Normalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist holder_count as a first-class column on every snapshot so snapshot gold queries and historical analysis can read holder_count directly without depending on raw JSON parsing.

**Architecture:** Extend `DexscreenStore.snapshots` with a nullable `holder_count` column, populate it on every snapshot insert, and backfill existing rows from `raw_json` during store initialization. Update holder-count lookup helpers and strict snapshot-gold analysis to prefer the structured column while keeping minimal compatibility for rows that still only have JSON payloads.

**Tech Stack:** Python, SQLite, pytest, existing `dexscreen.store.DexscreenStore`, `dexscreen.live_monitor`, and local analysis scripts.

---

### Task 1: Normalize snapshot holder_count storage

**Files:**
- Modify: `dexscreen/store.py`
- Modify: `dexscreen/live_monitor.py`
- Test: `dexscreen/tests/test_store.py`

- [ ] **Step 1: Write failing tests** for a `holder_count` snapshot column, direct persistence from `raw`, and preference for structured lookup over JSON parsing.
- [ ] **Step 2: Run targeted tests and confirm they fail** because the schema/insert path do not yet expose `holder_count` directly.
- [ ] **Step 3: Add `snapshots.holder_count`, write it during `insert_snapshot`, and update holder-count lookup helpers to read the column first.**
- [ ] **Step 4: Re-run targeted tests and confirm they pass.**

### Task 2: Backfill existing snapshot rows

**Files:**
- Modify: `dexscreen/store.py`
- Test: `dexscreen/tests/test_store.py`

- [ ] **Step 1: Write a failing test** that seeds a pre-migration DB with only `raw_json.holder_count` and expects initialization to backfill the new column.
- [ ] **Step 2: Run the targeted test and confirm it fails** because no backfill runs today.
- [ ] **Step 3: Implement a lightweight initialization backfill** that fills `snapshots.holder_count` from `raw_json` where the structured column is null.
- [ ] **Step 4: Re-run targeted tests and confirm they pass.**

### Task 3: Refresh snapshot-gold analysis and missed-alert diagnostics

**Files:**
- Modify: local analysis script/output generation path as needed
- Runtime/Data: `dexscreen/output/dexscreen.db`, `dexscreen/output/gold_hunter/*`

- [ ] **Step 1: Recompute strict snapshot gold counts** using structured `snapshots.holder_count`.
- [ ] **Step 2: Quantify why formal alerts missed snapshot gold dogs** by separating holder-data absence from gate strictness / uncovered snapshot-only recall issues.
- [ ] **Step 3: Save a fresh strict snapshot export and summarize the root-cause counts with SQL evidence.**
