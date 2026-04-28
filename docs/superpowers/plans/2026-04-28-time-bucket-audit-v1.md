# Time Bucket Audit V1

## Goal
Add a strict formal-alert trigger-time breakdown to `live_goal_completion_audit` so time-of-day can be measured from the same audit surface that we use for gold ACC experiments.

## Scope
This branch does **not** change live alert thresholds or narrative adjudication behavior.
It adds audit-only aggregation so future strategy branches can answer:
- which PT buckets have the weakest formal gold ACC,
- whether that weakness is broad or concentrated in boundary/pre-holder families,
- whether time belongs in formal rules, evidence vetoes, or only investigation priority.

## Changes
Files touched:
- `dexscreen/output/update_live_goal_completion_audit.py`
- `dexscreen/tests/test_live_goal_completion_audit.py`

Added:
- PT bucket classifier (`00-05`, `06-11`, `12-17`, `18-23`)
- `strict_outcomes_by_trigger_time_bucket` audit section
- consistent settled-status handling so `pending_*` rows do not count as completed
- regression test covering four PT buckets plus a pending row

## Verification
- `PYTHONPATH=/home/john/eth/.worktrees/exp-time-bucket-audit-v1 pytest -q dexscreen/tests/test_live_goal_completion_audit.py`
- result: `18 passed, 1 warning`

## Current Observation
Using the new aggregation against the current root DB (`/home/john/eth/dexscreen/output/dexscreen.db`):
- `00-05 PT`: `101 completed / 15 gold` → `14.85%`
- `06-11 PT`: `40 completed / 1 gold` → `2.5%`
- `18-23 PT`: `38 completed / 3 gold` → `7.89%`
- `12-17 PT`: only `2` completed samples

Interpretation:
- the weakest current bucket is `06-11 PT`, not overnight US sleep hours
- time should next be tested as a **boundary-lane soft prior / stricter veto window**, not a hard global gate
- current live improvement still appears dominated by quant + automated evidence veto, not narrative-agent promotion
