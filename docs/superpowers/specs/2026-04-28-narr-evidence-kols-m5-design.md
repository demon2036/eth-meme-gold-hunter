# Narrative Evidence High-KOL Low-Tape Veto V1 Design

## Objective
Improve formal ETH gold-dog accuracy by vetoing a historically weak formal cluster where social/KOL heat is present but short-horizon tape quality is too weak.

## Context
Latest mainline settled formal review now shows:

- baseline strict formal gold ACC: `22 / 196 = 11.22%`
- candidate weak cluster: `kols >= 3 && m5_change_pct < 30`
- completed rows removed by this veto: `36`
- gold rows removed by this veto: `0`
- projected formal gold ACC after veto: `22 / 160 = 13.75%`

This is currently stronger than the already-launched `06–11 PT + kols > 0` veto branch.

## Recommended Approach
Apply an experiment-scoped pre-store formal veto:

1. Let normal quant row construction run.
2. After the row is classified inside `enrich_board_with_alert_outcomes(...)`,
3. if the row is a formal candidate (`hard_pass` or `boundary_formal`),
4. and `kols >= 3`,
5. and `m5_change_pct < 30`,
6. then set it to non-alert-eligible before formal alert emission.

## Why This Approach
- Covers both hard-pass and boundary formals.
- Avoids forcing boundary rows through narrative adjudication when the quant profile is already historically toxic.
- Keeps the change local to formal emission instead of spreading new conditions into every upstream quant gate.
- Cleanly isolates this rule as a branch-specific experiment.

## Non-Goals
- Do not affect near-miss promotion lanes.
- Do not rewrite existing fast-prefetch narrative logic.
- Do not mix smart-wallet address persistence changes into this experiment.

## Validation
The branch should prove:

1. A hard-pass formal row with `kols >= 3 && m5_change_pct < 30` is blocked from entering `ENTER_100`.
2. A boundary formal row with the same pattern is blocked before formal emission.
3. A hard-pass formal row outside the veto condition still formalizes normally.
