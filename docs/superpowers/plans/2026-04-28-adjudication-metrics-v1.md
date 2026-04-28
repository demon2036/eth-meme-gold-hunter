# Adjudication Metrics V1 Plan

## Goal
Expose adjudication-specific runtime metrics so experiment branches can be compared using the correct queue and decision signals instead of overloading the report queue field.

## Scope
- keep existing `queue` payload for compatibility
- add explicit `report_queue`, `adjudication_queue`, and `adjudication_summary`
- propagate those metrics into observer, audit, and experiment ledger outputs
- verify with targeted tests only; do not change alert decisions in this branch
