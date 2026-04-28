# Fast Evidence Movers Boundary V1 Plan

## Goal
Improve formal gold-dog ACC by downgrading mover-tagged direct-quant hard-pass rows into boundary rows that must pass fast-evidence narrative adjudication before becoming formal alerts.

## Base

- base branch: `exp/narr-evidence-fast-evidence-v1`
- base commit at branch creation: `d2e995b feat: restore persisted runtime adjudication state`

## Task 1: Lock the new classifier behavior

- [ ] Add a failing test proving a direct-quant hard-pass row becomes `BOUNDARY_FORMAL_CLASS` when `source_tags` contains `movers`.
- [ ] Add a failing test proving such a row routes into `quant_formal->pending_narrative` during board enrichment when no adjudication state exists.

## Task 2: Implement the minimal downgrade

- [ ] Add a helper in `dexscreen/live_monitor_narrative_adjudication.py` that recognizes mover-tagged direct-quant hard-pass rows.
- [ ] Update `classify_narrative_candidate(...)` so those rows downgrade to `BOUNDARY_FORMAL_CLASS`.
- [ ] Reuse the existing fast-evidence adjudication path unchanged after classification.

## Task 3: Verify and launch

- [ ] Run targeted tests for live monitor narrative adjudication and snapshot locking.
- [ ] Run the broader fast-evidence regression bundle.
- [ ] Commit the branch.
- [ ] Launch a branch-local monitor and refresh audit/ledger for live comparison.

## Expected comparison target

Compare this branch against:

- `38083` evidence
- `61883` fast-evidence
- `62883` fast-evidence xpf8

Primary metric:

- formal gold ACC (`strict_outcomes.gold_dog_hit_rate_pct`)

Secondary metrics:

- pending narrative depth
- formal alert count
- whether mover-assisted hard-pass rows now settle into veto/reject instead of direct formal emission
