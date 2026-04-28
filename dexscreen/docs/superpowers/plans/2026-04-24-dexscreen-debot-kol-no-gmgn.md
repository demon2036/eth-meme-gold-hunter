# Dexscreen Debot KOL No-GMGN Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove GMGN from dexscreen, enrich ETH report candidates with Debot KOL holding data via non-API page-side extraction, prioritize KOL-held tokens in report output, and cap report enrichment concurrency at 5.

**Architecture:** Reuse dexscreen's existing ETH discovery/report scripts instead of introducing a new service. Replace the movers GMGN discovery path with DexScreener-backed discovery, add a focused Debot enrichment client that extracts KOL-related fields without relying on Debot API contracts, and thread the new fields through ranking, JSON output, and HTML rendering.

**Tech Stack:** Python 3, requests, stdlib concurrency primitives, pytest.

---

### Task 1: Freeze the expected behavior in tests

**Files:**
- Modify: `tests/test_runner.py`
- Modify: `tests/test_eth_ignition_scan.py`
- Modify: `tests/test_eth_promo_scan.py`

- [ ] **Step 1: Write the failing test**
- [ ] **Step 2: Run targeted pytest commands to verify failures**
- [ ] **Step 3: Add only the minimal production changes required to satisfy each failing expectation**
- [ ] **Step 4: Re-run the targeted pytest commands until they pass**

### Task 2: Remove GMGN-backed movers discovery

**Files:**
- Modify: `runner.py`
- Modify: `config.py`
- Modify: `config.example.json`
- Modify: `README.md`
- Delete or stop using: `discovery.py`

- [ ] **Step 1: Write a failing runner test that asserts poll_movers_once no longer instantiates GMGN discovery**
- [ ] **Step 2: Run `pytest tests/test_runner.py::test_poll_movers_once_ranks_self_calculated_one_minute_diff -v` and confirm it fails for the expected dependency mismatch**
- [ ] **Step 3: Replace the GMGN discovery input with DexScreener-driven ETH candidate discovery inside `runner.py`**
- [ ] **Step 4: Remove now-dead GMGN config fields and docs references**
- [ ] **Step 5: Re-run the targeted runner tests**

### Task 3: Add Debot non-API KOL enrichment client

**Files:**
- Create: `debot.py`
- Modify: `models.py`
- Test: `tests/test_debot.py`

- [ ] **Step 1: Write failing tests for Debot page extraction / parsing behavior, including missing fields and KOL-present detection**
- [ ] **Step 2: Run `pytest tests/test_debot.py -v` and verify red state**
- [ ] **Step 3: Implement the smallest Debot enrichment client and result model that can fetch/parse KOL data without using the Debot API contract directly**
- [ ] **Step 4: Re-run `pytest tests/test_debot.py -v` until green**

### Task 4: Thread KOL fields through report ranking and output

**Files:**
- Modify: `runner.py`
- Modify: `eth_ignition_scan.py`
- Modify: `eth_promo_scan.py`
- Modify: `models.py`
- Modify: `tests/test_runner.py`
- Modify: `tests/test_eth_ignition_scan.py`
- Modify: `tests/test_eth_promo_scan.py`

- [ ] **Step 1: Write failing tests for `has_kol_holders`, `kols`, `kols_holds`, and KOL-first ordering**
- [ ] **Step 2: Run targeted tests and verify they fail for missing fields/order**
- [ ] **Step 3: Implement output schema and ordering changes with no extra abstraction**
- [ ] **Step 4: Re-run tests until green**

### Task 5: Cap enrichment concurrency at 5 and verify end-to-end output

**Files:**
- Modify: `runner.py` or the new Debot enrichment helper
- Modify: `tests/test_runner.py`

- [ ] **Step 1: Write a failing test that proves report enrichment concurrency is capped at 5**
- [ ] **Step 2: Run the targeted test and verify the red state**
- [ ] **Step 3: Implement bounded concurrency with the simplest clear mechanism**
- [ ] **Step 4: Re-run the test until green**
- [ ] **Step 5: Run the relevant pytest suite and one real report generation command to verify JSON/HTML output**
