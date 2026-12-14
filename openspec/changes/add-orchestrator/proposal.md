Issue: #21

# Proposal

## Why

A run dispatches one hardcoded check, documents never reach a case, a source outage leaves a check
unverified forever, and nothing guarantees that a case in `processing` can still move.

## What Changes

- Country pack `country_packs/ar/` (pack version, connector check definitions, default policy
  `pol_ar_default`). The run pins the policy and pack version on the submission.
- Check planner: from the policy, one check run per connector check (`business_existence`,
  `apocryphal_invoicer`, `registry_existence`, `credit_signal`) with its connector tasks, and one
  document check per required document type and per uploaded optional type.
- `POST /v1/submissions/{id}/documents` stores a PDF for a pending submission; an owner-run job
  sends it to the document pipeline and stores the extraction or the intake rejection.
- Explicit state machine: allowed submission and check run transitions; any other transition
  raises. The case advances whenever an input settles: settled checks are evaluated, and a case
  whose checks are all completed is decided (`rejected` only on hard facts, else `needs_review`).
- Durable timers as rows: an `unverified` check with `source_unavailable` gets a re-check at
  `next_run_at` with exponential backoff from 15 minutes within a 24 hour budget; a connector task
  nobody claimed past its deadline completes as `unavailable`. A case left alone by its re-checks
  is decided again when they finish.
- Invariant checker: a case in `processing` with no pending task, document or timer is repaired
  once and reported if it recurs.
- `GET /v1/submissions/{id}/checks` lists the check runs.

Out of scope: the declarative rule pack, auto-approve, decision records and RFI items (#22), the
`pending_rfi` loop (#34), document webhooks, the `policy_id` request field.

## Capabilities

### New Capabilities

- `submission-documents`: uploading documents to a submission and extracting them through the
  document pipeline.

### Modified Capabilities

- `submission-run`: planned checks, state machine, timers, re-checks and the invariant checker.

## Impact

`country_packs/ar`, `apps/web` (migration, models, planner, jobs, endpoints, grants),
`contracts/openapi/v1.yaml`, `config/recurring.yml`.
