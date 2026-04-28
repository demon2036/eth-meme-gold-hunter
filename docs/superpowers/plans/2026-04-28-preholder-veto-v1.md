# Preholder Veto V1 Plan

## Goal
Improve formal gold ACC by tightening the historically weak pre-holder follow-up formal path.

## Evidence
Historical root-db gate analysis:
- `pre_holder_follow_up_holder_confirmed_still_tradeable`
- completed alerts: 43
- 1h gold rate: 6.98%

## Scope
- keep existing fast-prefetch adjudication path
- only change boundary-formal handling for pre-holder follow-up rows
- require stronger evidence to allow formalization
- keep other boundary paths unchanged

## Tasks
1. Add failing tests for strict pre-holder veto behavior.
2. Implement a pre-holder-specific strict override in adjudication.
3. Run targeted regression.
4. If green, decide whether to launch a dedicated pre-holder-veto live instance.
