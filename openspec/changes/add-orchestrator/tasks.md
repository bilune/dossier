# Tasks

## 1. Pack and model

- [ ] 1.1 Country pack `ar` (pack version, connector checks, `pol_ar_default`) and its loader
- [ ] 1.2 Migration: documents, task run generation, pinned policy and pack, repair stamp; row-level security and grants
- [ ] 1.3 Submission and check run state machines that raise on illegal transitions

## 2. Documents

- [ ] 2.1 Upload endpoint with its OpenAPI operation
- [ ] 2.2 Extraction job against the document pipeline with retries

## 3. Orchestration

- [ ] 3.1 Planner and run endpoint planning every check of the policy
- [ ] 3.2 Evaluators for the connector and document checks; advance and decide
- [ ] 3.3 Timers job: re-checks with backoff and overdue tasks
- [ ] 3.4 Invariant checker job
- [ ] 3.5 Checks endpoint with its OpenAPI operation

## 4. Verification

- [ ] 4.1 Model, request and job specs; the outage-and-recovery scenario spec; `make check` passes
