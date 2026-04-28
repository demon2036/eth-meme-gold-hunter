# Fast Evidence Adjudicator Design

## Problem

`exp/narr-evidence-v1` already added fast prefetch decisions, but the current heuristic is still too coarse:

- any non-empty narrative string can count as “real narrative,” even if it only describes launch plumbing,
- boundary formal rows can still survive on partial evidence without enough secondary support,
- this leaves a precision leak exactly where formal ACC is supposed to be protected.

## Design intent

Keep the current architecture lightweight and fast, but make the decision boundary sharper.

### 1. Narrative truthiness must exclude launch plumbing

The following should **not** count as real catalysts by themselves:

- `self_launch/baseline_only`
- `only launch plumbing`
- official `now live`
- `live on Ethereum`
- plain relaunch / migration copy with no separate narrative driver

These markers should block promote/allow unless other fields provide a genuine narrative driver.

### 2. Distribution should prefer trusted prefetch evidence

Trusted distribution should come from:

- pre-T0 or near-T0 exact-CA style evidence,
- non-rejected, non-low-signal prefetch hits,
- or an explicit parsed distribution path that is not itself baseline-only / null.

Weak, rejected, or purely official self-launch artifacts should not count.

### 3. Partial evidence needs secondary quant support

When only one side of the story is present (`narrative` xor `distribution`), a boundary-formal row should be kept only if it also has strong secondary support, such as:

- smart-wallet presence,
- stronger KOL holder evidence,
- or clearly strong tape/liquidity continuation.

Otherwise it should be vetoed instead of soft-allowed.

## Expected outcome

This ratchet should:

- cut false positive formal alerts caused by self-launch / fake narrative rows,
- preserve strong evidence names,
- and keep the high-precision evidence line moving upward without collapsing recall by defaulting everything to veto.
