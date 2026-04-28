# Narrative Adjudication + Ratchet Experiment Design

**Status:** Approved for planning / execution handoff via inline session on 2026-04-27
**Date:** 2026-04-27

## Goal

Build a production-grade ETH live alert workflow that:

1. keeps the existing quant / promotion engine as the first-pass discovery layer,
2. inserts a lightweight narrative adjudication layer before formal alerts are recorded,
3. records which strategy / experiment / decision path produced every alert,
4. supports AutoResearch-style branch experiments where only winning changes are inherited, and
5. improves both formal gold-dog precision (ACC) and snapshot gold recall without breaking live monitoring latency.

The first-principles objective is not “generate fancier reports.” The objective is:

- formal alerts should convert into real gold-dog outcomes at a materially higher rate;
- obvious snapshot gold dogs should be missed less often; and
- every alert should be attributable to the exact strategy / experiment / adjudication path that emitted it.

## Non-Goals

- Replacing the existing quant engine with a pure narrative model.
- Blocking the scan loop on long-running Codex investigations.
- Rewriting the entire live monitor into a new service before proving value.
- Treating the existing 720-second report runner as the real-time alert adjudicator.
- Hiding failed experiments instead of logging and comparing them.

## Hard Success Criteria

The system is only considered correct if it satisfies all of the following:

1. **Formal alert provenance**
   - Every formal alert carries structured provenance describing which experiment / strategy emitted it.
   - At minimum the persisted alert payload must identify:
     - strategy experiment id
     - git branch / logical strategy branch name
     - adjudicator mode
     - decision path
     - adjudicator result / failure reason when applicable

2. **Boundary narrative adjudication**
   - The live monitor can classify rows into hard-pass, boundary-formal, promotable-near-miss, and hard-reject buckets.
   - Boundary-formal rows can be allowed or vetoed by a lightweight narrative adjudicator.
   - Promotable near-miss rows can be promoted or rejected by the same lightweight adjudicator.

3. **Non-blocking runtime**
   - The main scan loop must not synchronously wait for narrative adjudication.
   - Lightweight adjudication must run through an asynchronous queue / worker path.
   - The system must keep operating when adjudication is slow or unavailable.

4. **Experiment ratchet**
   - The project can be run as a branch-based experiment loop where each experiment has a unique identifier and ledger.
   - Winning experiments are promoted to the current-best line; losing experiments are not inherited.

5. **Operator-visible evidence**
   - Runtime outputs must expose enough evidence to explain why an alert fired or did not fire.
   - Gate-level and experiment-level comparisons must be queryable from generated outputs.

## Current Codebase Reality

The existing `dexscreen` code already provides the right foundation, but not the full requested loop:

- `dexscreen/live_monitor.py` already merges quant sources, applies multiple follow-up promotions, persists snapshots, and records formal alerts.
- `row_is_formal_alert_eligible(...)` already defines the current formal alert boundary.
- `record_alert(...)` payloads already carry rich gate/source context such as `report_gate_source`, `report_gate_hits`, and follow-up reasons.
- `generate_report_run(...)` already runs Codex narrative analysis, but it is asynchronous, markdown-oriented, and uses a 720-second timeout that is far too heavy for the formal alert critical path.
- `prefetch_x_ca_evidence(...)` and the fast fallback report logic already provide a seed for lightweight narrative evidence gathering.
- `strict_outcomes`, `forward_audits`, `live_gainer_recall`, and `live_gainer_recall_counterfactual` already provide the right measurement substrate for precision / recall experiments.

However, the current implementation does **not** yet satisfy the requested objective because it lacks:

- a lightweight real-time narrative adjudicator that can affect formal alert decisions,
- structured per-alert experiment provenance fields,
- a branch / experiment ledger that ratchets winners forward,
- explicit runtime fallbacks and tripwires for adjudication failure,
- and a formal implementation plan for the experiment system itself.

## Core Design Decisions

### 1. Keep quant as the base engine, not the final judge

The quant engine remains the first-pass system of record for discovery:

- ignition
- mover
- pre-holder follow-up
- source-blind follow-up
- late-pre100 live-context follow-up
- snapshot-gold follow-up

This preserves speed and the current proven recall pathways.

### 2. Insert narrative adjudication after promotions but before formal alert recording

The correct insertion point is:

1. merge live sources
2. apply quant promotions
3. classify candidate into alert bucket
4. if needed, adjudicate narratively
5. then record formal alert

This design avoids rewriting the live engine while still allowing narrative logic to affect what becomes a formal alert.

### 3. Split narrative work into lightweight adjudication and deep reporting

Two different narrative lanes are required:

- **Lightweight adjudicator**
  - small context
  - structured result
  - strict timeout
  - used for real-time alert decisions

- **Deep report runner**
  - long timeout
  - markdown output
  - used for research / forensics / post-hoc review

The existing report runner should be preserved but demoted to the second lane.

### 4. Use boundary-first rollout, full-prealert as an experiment

The initial production rollout should be boundary-only:

- hard-pass quant rows go straight through
- hard-reject rows do not consume agent budget
- only boundary-formal and promotable-near-miss rows reach the lightweight adjudicator

Full-prealert adjudication remains valuable, but should start as an isolated experiment branch, not the production default.

### 5. Treat experiments like ratchets, not hand-tuned branches

Every experiment must be measurable and attributable.

- each experiment has a unique identifier
- each alert stores which experiment emitted it
- each experiment writes a ledger summarizing precision / recall / latency / volume
- only winning experiments get promoted to the current-best line

## Candidate Classes

Rows should be classified into four operational buckets:

1. **Hard Pass**
   - quant confidence is already high enough
   - no narrative adjudication required

2. **Boundary Formal**
   - currently formal-eligible, but weak or risky enough that narrative veto is justified

3. **Promotable Near-Miss**
   - not currently formal-eligible, but close enough to justify narrative promotion

4. **Hard Reject**
   - too weak / too late / too many blockers to justify agent budget

This classification is the shared foundation for both production and experiments.

## Lightweight Narrative Adjudicator

### Inputs

The lightweight adjudicator should use a minimal, structured context:

- normalized row summary
- gate source / gate hits
- enter-100 blockers
- holder / KOL / MC / liquidity / m5 / h1 / h6 metrics
- official URLs and brief description when available
- prefetch evidence from `prefetch_x_ca_evidence(...)`

### Outputs

It must return structured machine-readable decisions, not long markdown:

- `ALLOW_FORMAL`
- `VETO_FORMAL`
- `PROMOTE_TO_FORMAL`
- `REJECT`
- `TIMEOUT`

Accompanying fields:

- `narrative_driver_present`
- `distribution_present`
- `launch_plumbing_only`
- `contract_match_confidence`
- `failure_reason`
- `decision_reason`

### Runtime Contract

- soft deadline: ~8–12 seconds
- hard deadline: ~20–25 seconds
- asynchronous execution only
- no scan-loop blocking

## Timeout and Failure Policy

Timeout behavior must differ by class:

### Boundary Formal
- timeout -> allow with timeout tag
- rationale: this row already passed the quant formal line; timeout should not automatically erase recall

### Promotable Near-Miss
- timeout -> no promote; retain as shadow / audit item
- rationale: narrative evidence is required to justify raising a near-miss into formal alert status

Failure reasons should be structured:

- `timeout`
- `contract_mismatch`
- `launch_plumbing_only`
- `no_distribution_found`
- `narrative_missing`
- `source_fetch_error`
- `model_inconclusive`

## Runtime Safety / Degradation

The system must degrade automatically when adjudication health worsens.

Tripwires:

- adjudication queue depth too high
- p95 latency above budget
- timeout rate above threshold

Degradation path:

1. `full-prealert` -> `boundary-only`
2. `promote+veto` -> `veto-only`
3. `quant-only + shadow capture`

This guarantees that live monitoring continues even during agent instability.

## Experiment Provenance Model

Every formal alert and relevant forward-audit record should carry provenance fields such as:

- `strategy_experiment_id`
- `strategy_branch`
- `adjudicator_mode`
- `decision_path`
- `adjudicator_result`
- `adjudicator_failure_reason`
- `candidate_class`

This makes later root-cause analysis practical rather than anecdotal.

## Experiment Ratchet Workflow

The repository should support a branch-driven workflow:

- `mainline/quant-baseline`
- `ratchet/current-best`
- `exp/narr-boundary-v1`
- `exp/narr-full-prealert-v1`
- `exp/recall-promote-v1`
- etc.

Each branch must answer one clear question.

Winning experiments are promoted forward; losing experiments leave behind only their ledger evidence.

## Evaluation Model

Each experiment ledger should include:

### Primary metrics
- formal gold ACC (`strict_outcomes.gold_dog_hit_rate_pct`)
- formal gold hits
- completed formal alerts

### Coverage metrics
- recall since experiment start (`live_gainer_recall_since_observer_start`)
- counterfactual fixed count
- still-open actionable count

### Runtime metrics
- adjudication p50 / p95 latency
- timeout rate
- queue backlog
- pending alert counts

### Diagnostic metrics
- by-gate outcomes
- by-source outcomes
- veto vs promote contribution
- alert volume shifts

An experiment should not be considered a winner merely because it reduced alert count enough to inflate raw precision.

## Repository / Workspace Reality

`/home/john/eth` is not currently a git repository.

That is not a reason to avoid the design; it simply means the first implementation slice must bootstrap:

- repo initialization
- `.gitignore`
- baseline branch naming
- worktree support

This is required to satisfy the user’s explicit request for AutoResearch-style branch iteration.

## Initial Implementation Slice

The first implementation slice should prioritize four outcomes:

1. bootstrap the local experiment repository and isolated worktree workflow,
2. add structured experiment provenance to formal alerts and runtime payloads,
3. add a lightweight asynchronous narrative adjudicator in boundary-only mode,
4. add an experiment ledger generator that aggregates precision / recall / latency by experiment and by gate.

Only after these land should more aggressive experiments (full-prealert, stronger promotions, richer narrative prompts) be layered on.

## Risks and Mitigations

### Risk: The agent path harms live latency
Mitigation: async worker path + hard deadlines + automatic degradation.

### Risk: The agent path inflates precision by killing too many alerts
Mitigation: ratchet ledger must track alert volume and recall guardrails, not just ACC.

### Risk: Provenance fields become inconsistent across alerts and audits
Mitigation: centralize provenance payload construction in one helper.

### Risk: Repository bootstrap creates tracking noise
Mitigation: first implementation task explicitly covers `.gitignore`, branch naming, and worktree-ready layout.

## Approval Summary

This design is approved for implementation planning and execution with the following rollout preference:

- production default: boundary-only adjudication
- parallel experiment: full-prealert on isolated experiment branches
- mandatory alert attribution: every alert must say which strategy / experiment emitted it
