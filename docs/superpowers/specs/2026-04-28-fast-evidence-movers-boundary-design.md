# Fast Evidence Movers Boundary V1 Design

## Objective
Improve formal gold-dog ACC by taking a noisy direct-quant subfamily out of automatic formal emission:

- rows that would otherwise classify as `HARD_PASS_CLASS`
- but carry `movers` in `source_tags`

Instead of going straight to formal alerts, these rows should be downgraded into `BOUNDARY_FORMAL_CLASS` so the fast-evidence narrative adjudicator decides whether they stay formal.

## Why this branch

Recent branch-local review of weak live strategies showed a recurring 1h miss pattern:

- direct quant rows with `source_tags` including `movers`
- already holder-confirmed and alert-eligible
- but with weak continuation after alert despite looking strong on the board

The weak branches were especially sensitive:

- `time_kols`: recent completed 1h ACC `5 / 11 = 45.45%`
- `time_preholder`: recent completed 1h ACC `4 / 13 = 30.77%`

Within those recent settled samples, `movers`-bearing hard-pass rows contributed a disproportionate share of misses. The goal is not to ban movers globally, but to stop letting that subfamily bypass narrative checks.

## Design choice

Add a narrow classifier override:

1. Start from the existing fast-evidence classifier.
2. If a row is formal and direct-quant eligible,
3. and it has no follow-up-family reason,
4. but `source_tags` includes `movers`,
5. then classify it as `BOUNDARY_FORMAL_CLASS` instead of `HARD_PASS_CLASS`.

This preserves:

- hard-pass behavior for direct quant rows without movers
- existing boundary handling for preholder / source-blind / late / snapshot follow-up families
- the fast-evidence narrative adjudication logic already tightened on this branch family

## Expected effect

- fewer noisy mover-assisted direct-quant rows go straight to formal alerts
- these rows are forced through fast narrative/distribution adjudication first
- hits with real narrative support can still survive
- low-quality mover-assisted formals should convert into veto / reject more often than live-monitor formal alerts

## Non-goals

- do not change low-level quant gates
- do not globally veto all `movers` rows
- do not change recall bookkeeping or outcome windows
- do not mix smart-wallet identity persistence changes into this branch
