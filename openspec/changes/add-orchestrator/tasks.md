# Tasks

## 1. Pack and model

- [x] 1.1 Country pack `ar` (pack version, connector checks, `pol_ar_default`) and its loader
- [x] 1.2 Migration: documents, task run generation, pinned policy and pack, repair stamp; row-level security and grants
- [x] 1.3 Submission and check run state machines that raise on illegal transitions

## 2. Documents

- [x] 2.1 Upload endpoint with its OpenAPI operation
- [x] 2.2 Extraction job against the document pipeline with retries

## 3. Orchestration

- [x] 3.1 Planner and run endpoint planning every check of the policy
- [x] 3.2 Evaluators for the connector and document checks; advance and decide
- [x] 3.3 Timers job: re-checks with backoff and overdue tasks
- [x] 3.4 Invariant checker job
- [x] 3.5 Checks endpoint with its OpenAPI operation

## 4. Verification

- [x] 4.1 Model, request and job specs; the outage-and-recovery scenario spec; `make check` passes
