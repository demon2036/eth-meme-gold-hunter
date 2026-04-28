# Prefetch Adjudication V1 Plan

## Goal
Turn narrative adjudication from a timeout scaffold into a real fast-evidence decision path that can promote `promotable_near_miss` rows and veto or allow `boundary_formal` rows using lightweight same-process evidence.

## Scope
- keep the async adjudication queue
- reuse `build_report_summary`, `prefetch_x_ca_evidence`, `build_prefetch_fallback_report`, and `parse_agent_alert_decision`
- add structured adjudication mapping for `ENTER_SMALL/WATCH/AVOID`
- preserve timeout defaults as a degradation fallback
- verify with targeted tests only before runtime rollout

## Tasks
1. Add failing tests for evidence-driven adjudication results on boundary and promotable rows.
2. Implement a lightweight helper that maps fast report evidence into structured adjudication decisions.
3. Wire `_run_adjudication()` to execute the fast evidence path before falling back to timeout defaults.
4. Re-run targeted regression for narrative adjudication and live monitor manager/runtime helpers.
5. Only after green verification, consider restarting a new experiment instance from this branch.
