# ETH Strategy Atlas Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a polished standalone dashboard for comparing live ETH strategy lines and drilling into each strategy's alert outcomes.

**Architecture:** Add a standalone Python HTTP service that aggregates branch-local strategy data and serves a same-origin frontend. Keep strategy configuration, aggregation logic, and frontend rendering in separate modules.

**Tech Stack:** Python, sqlite3, BaseHTTPRequestHandler, inline HTML/CSS/JS, pytest

---

### Task 1: Strategy aggregation layer
- [ ] Add strategy specs for baseline and active experiments
- [ ] Query branch-local SQLite for summary and alert detail rows
- [ ] Load runtime/process health from live APIs and pid files

### Task 2: Frontend rendering
- [ ] Render a high-quality strategy matrix overview
- [ ] Render strategy detail drill-down with per-alert ledger
- [ ] Support client-side alert filtering for all / gold / miss / pending

### Task 3: Verification
- [ ] Add tests for summary/detail aggregation
- [ ] Add tests for process uptime parsing
- [ ] Add frontend render-contract tests
- [ ] Run pytest and live HTTP smoke checks
