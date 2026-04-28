# Narrative Evidence Any-KOL Low-Tape Veto V1 Design

## Objective
Increase true formal-alert gold ACC by vetoing a broader historically weak cluster: rows with **any KOL presence** but still too little short-horizon tape quality.

## Context
Latest settled baseline-formal review showed:

- settled completed formal alerts: `192`
- settled 1h gold hits: `23`
- current settled ACC: `23 / 192 = 11.98%`
- candidate weak cluster: `kols >= 1 && m5_change_pct < 35`
- completed rows removed by this veto: `57`
- gold rows removed by this veto: `0`
- projected settled ACC after veto: `23 / 135 = 17.04%`

This outperforms the earlier narrower `kols >= 3 && m5_change_pct < 30` veto in both removal power and projected zero-gold-loss precision lift.

## Recommended Approach
Apply an experiment-scoped pre-store formal veto:

1. Let normal quant row construction run.
2. After formal candidate classification inside `enrich_board_with_alert_outcomes(...)`,
3. if the row is a formal candidate (`hard_pass` or `boundary_formal`),
4. and `kols >= 1`,
5. and `m5_change_pct < 35`,
6. then block formal alert emission before storage.

## Why This Approach
- It directly targets the larger live + settled false-positive family already observed in evidence / baseline review.
- It still preserves zero-KOL rows, which are currently much stronger than KOL-bearing low-tape rows.
- It remains localized to the formal convergence point, keeping upstream quant gates unchanged.
- It preserves clean provenance so dashboard comparison remains trustworthy.

## Non-Goals
- Do not alter near-miss promotion rails.
- Do not mix time-window veto logic into this branch.
- Do not add smart-wallet address persistence work into this branch.

## Validation
This branch should prove:

1. A hard-pass formal row with `kols = 1` and `m5_change_pct = 34` is vetoed.
2. A boundary formal row with the same pattern is vetoed before narrative waiting.
3. A `kols = 0` low-tape row still formalizes.
4. A `kols = 1` row at `m5_change_pct = 35` still formalizes.
