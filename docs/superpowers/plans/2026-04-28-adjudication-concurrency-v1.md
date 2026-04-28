# Adjudication Concurrency V1 Plan

## Goal
Reduce live `pending_narrative` backlog in the fast-evidence experiment by allowing multiple adjudication workers to process the async queue in parallel.

## Scope
- add explicit adjudication concurrency configuration to live monitor runtime
- expose it through detached manager start/restart flow
- keep default behavior at 1 worker for baseline safety
- verify with targeted tests before launching a fourth experiment instance

## Tasks
1. Add failing tests for monitor and manager support of adjudication concurrency.
2. Implement configurable adjudication worker fan-out in `live_monitor.py`.
3. Pass the value through `manage_live_monitor_12h.py` and pid notes.
4. Run targeted regression.
5. If green, launch a dedicated concurrency experiment instance.
