# Narrative Evidence 06-11 PT KOL Veto V1 Design

## Objective
Improve formal ETH gold-dog accuracy by vetoing a newly isolated weak cluster inside the evidence strategy without disturbing stronger hours or hard-pass quant formals.

## Context
The current evidence strategy already uses fast-prefetch narrative adjudication to decide whether boundary formals stay formal. Offline review of settled formals isolated a much weaker cluster than the existing preholder-only branch:

- trigger time in `06–11 PT`
- `kols > 0`
- completed rows removed by this veto: `34`
- gold rows removed by this veto: `0`
- projected formal gold ACC improvement: from `21 / 184 = 11.41%` to `21 / 150 = 14.0%`

This makes the KOL-in-morning cluster a stronger candidate than the narrower preholder-only morning cluster.

## Recommended Approach
Apply a narrow post-adjudication veto override:

1. Let the existing evidence adjudication run unchanged.
2. If the row is a `BOUNDARY_FORMAL_CLASS` candidate,
3. and its trigger time resolves to `06–11 PT`,
4. and `kols > 0`,
5. then override any allow-style outcome to:
   - `decision = VETO_FORMAL`
   - `adjudicator_result = pt_06_11_kols_veto`

## Why This Approach
- Keeps hard-pass quant formals untouched.
- Limits the intervention to the weakest measured time bucket.
- Uses an already-stored quantitative feature (`kols`), so no extra external dependency is needed.
- Preserves experiment comparability with the preholder morning-veto branch.

## Non-Goals
- Do not globally penalize all KOL-bearing rows.
- Do not hard-gate all `06–11 PT` formals.
- Do not replace evidence adjudication with an agent-only decision path.
- Do not mix smart-wallet research changes into this experiment branch.

## Validation
The branch should prove:

1. Morning PT boundary rows with `kols > 0` are vetoed even when fast-prefetch would otherwise allow them.
2. The same shape outside `06–11 PT` keeps the allow path.
3. Morning PT boundary rows with `kols == 0` keep the allow path.
4. Existing narrative adjudication tests remain green.
