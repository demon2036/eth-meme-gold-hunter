# ETH 1m Movers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable ETH 1-minute diff monitor that discovers active meme-like ETH tokens, stores minute snapshots, and ranks movers using self-calculated 1m returns.

**Architecture:** Reuse the existing `dexscreen` Python package. Add a candidate discovery client for GMGN ETH trending tokens, extend `MarketApiClient` / store helpers for primary-pair snapshots and prior-snapshot lookup, then add a dedicated runner path that computes 1m diff from stored snapshots instead of trusting upstream `m1/m5` fields.

**Tech Stack:** Python 3, sqlite3, requests, subprocess (`npx gmgn-cli`), pytest

---

### Task 1: Lock the expected 1m-diff behavior in tests

**Files:**
- Create: `dexscreen/tests/test_movers.py`
- Modify: `dexscreen/tests/test_store.py`
- Modify: `dexscreen/tests/test_runner.py`

- [ ] Add a failing store test for selecting the latest prior snapshot inside a configurable 1m lookback window.
- [ ] Add a failing movers test for computing positive / negative percent diff from two snapshots.
- [ ] Add a failing runner test for `poll_movers_once()` returning movers ranked by self-computed 1m diff.
- [ ] Run targeted pytest commands and confirm they fail for the missing functionality.

### Task 2: Implement discovery + snapshot selection primitives

**Files:**
- Create: `dexscreen/movers.py`
- Create: `dexscreen/discovery.py`
- Modify: `dexscreen/models.py`
- Modify: `dexscreen/market_api.py`
- Modify: `dexscreen/store.py`

- [ ] Add dataclasses for discovery candidates and computed movers.
- [ ] Implement a GMGN trending discovery client using the official CLI.
- [ ] Implement DexScreener token-address lookup with primary-pair selection.
- [ ] Add store methods for prior-snapshot lookup within a time window.
- [ ] Run targeted pytest commands and confirm the new primitives satisfy the tests.

### Task 3: Add runner/config wiring and real output path

**Files:**
- Modify: `dexscreen/config.py`
- Modify: `dexscreen/config.example.json`
- Modify: `dexscreen/runner.py`
- Modify: `dexscreen/README.md`

- [ ] Add config for candidate discovery, lookback window, and mover filters.
- [ ] Add a `poll_movers_once()` path and CLI switches to run the new monitor.
- [ ] Emit ranked mover output to stdout and a JSON artifact path.
- [ ] Update README with the real command to run ETH 1m movers.

### Task 4: Verify end-to-end behavior

**Files:**
- No new files required unless verification reveals a gap.

- [ ] Run targeted pytest for the touched modules.
- [ ] Run the mover command once against live data.
- [ ] Inspect the produced output artifact and confirm it contains self-calculated 1m diff values.
