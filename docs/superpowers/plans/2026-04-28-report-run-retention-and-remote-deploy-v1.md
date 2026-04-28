# Report Run Retention and Remote Snapshot Deploy Plan

## Goal

Reduce non-essential local runtime storage growth, especially under `data/promo_report_runs`, and deploy a lightweight snapshot-monitoring runtime to the remote Ubuntu host without copying bulky local report history.

## Task 1: Lock retention behavior with tests

- Add a failing test proving successful report runs do not keep per-run `.codex_home` directories after completion.
- Preserve artifacts that still help analyze agent execution (for example report output and execution logs).

## Task 2: Implement minimal storage pruning

- Add a focused helper for report-run artifact pruning.
- Call it from `generate_report_run(...)` so cleanup happens on both success and handled timeout fallback paths.
- Keep the implementation minimal and safe: remove clearly non-essential heavy execution cache first.

## Task 3: Prepare remote lightweight monitor deployment

- Use the public GitHub repo plus pushed experiment branches as exploration context.
- Do not sync local `data/` or `.worktrees/`.
- Prefer a lightweight monitor launch that minimizes or disables automatic report generation on the 25 GB remote host.

## Verification

- Run targeted `test_live_monitor_report_run.py`.
- Inspect the final diff to confirm cleanup is isolated and deployment assumptions are documented in branch history.
