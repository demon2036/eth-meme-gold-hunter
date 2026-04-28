# Goal.md ACC Objective Refresh Plan

## Goal

Refresh `goal.md` so it explicitly defines the system's first-principles final goals as:

1. formal-alert gold ACC: how many matured formal alerts are true gold dogs; and
2. snapshot-gold hit rate: how many snapshot-confirmed gold dogs were actually covered by timely formal alerts.

Use the current in-code gold definition rather than inventing a new one, and make the default live decision flow explicit: strong quant evidence may directly emit a formal alert; boundary or uncertainty-heavy cases must route through agent/codex narrative adjudication.

## Current gold definition to preserve

- price hit required first
- peak market cap must be at least `100,000 USD`
- holder count must be strictly greater than `100`

## Tasks

### Task 1: Rewrite the north-star objective language

- Replace vague “precision / recall” top-level wording with the two explicit final goals.
- Keep anti-cheating language: the system may not simply alert less to improve headline metrics.

### Task 2: Make metrics and gold terminology concrete

- State the current gold-dog definition in plain language using the current system thresholds.
- Add explicit formulas for formal-alert gold ACC and snapshot-gold hit rate.
- Keep supporting metrics as subordinate guardrails rather than the top-level objective.

### Task 3: Make the quant-vs-agent operating model explicit

- State that strong quant evidence may directly emit formal alerts without agent review.
- State that boundary / uncertain / narrative-dependent cases must route through codex/agent investigation before becoming formal alerts.
- Preserve the rule that any delay caused by investigation moves the true `T_alert` baseline forward.

### Task 4: Add codex execution self-correction rules

- Require active review of historical codex/agent execution behavior, not just token outcomes.
- Require correction of recurring bad investigation patterns, wrong branches of analysis, and slow manual loops.
- Require pre-writing code for repeated data acquisition / preprocessing / evidence collection tasks whenever that can reduce real-time agent latency.

## Verification

- Review the final `goal.md` diff to ensure:
  - both final goals are named explicitly;
  - the current gold definition matches code;
  - quant direct-report vs agent adjudication rules are clear; and
  - codex self-correction / pre-automation expectations are explicit.
