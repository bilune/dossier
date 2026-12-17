# Design

## Country pack and policy

`country_packs/ar/pack.yaml` holds the pack version; `checks.yaml` names each connector check's
inputs (capability and subject); `policies/pol_ar_default.yaml` lists the checks to run, required
and optional document types and the auto-approve flag (off). Every `ar` submission uses
`pol_ar_default` until submissions carry a `policy_id`. The run stores `policy_id` and
`pack_version` on the submission.

## State machine

Submission transitions:

| From | To |
|---|---|
| `pending` | `processing` |
| `processing` | `needs_review`, `pending_rfi`, `approved`, `rejected` |
| `needs_review` | `pending_rfi`, `approved`, `rejected` |
| `pending_rfi` | `processing`, `needs_review` |

`approved` and `rejected` are terminal. A transition to the current status is a no-op; anything else
raises `Submission::IllegalTransition`. Check runs go `pending -> running -> completed`, and
`completed -> running` starts a new attempt (re-check or re-plan).

`SubmissionRun.advance!` is the only place that evaluates checks and decides. It runs under the
submission's row lock, evaluates every running check whose inputs are settled, schedules re-checks,
and decides once every check is completed. It is called by the run, the result collector, the
document extraction job, the timers and the invariant checker, and is idempotent.

Lock order is always submission first, then its check runs, so the collector, the timers and the
extraction job cannot deadlock each other.

## Inputs and settlement

A connector check's inputs are its tasks of the current attempt (`connector_tasks.run_generation`
equals `check_runs.attempt`); they are settled when all are collected. A document check's inputs
are the submission's current documents of its type (the latest upload for single-instance types,
every upload for `dni`); they are settled when none is pending extraction.

## Evaluators

Ruby evaluators in `app/checks` until the rule pack (#22) replaces them:

- `business_existence`: unchanged.
- `apocryphal_invoicer`: `fail` `apocryphal_listed` when listed, `pass` when not.
- `registry_existence`: `pass` with a registry record, `warn` `registry_record_missing` without.
- `credit_signal`: `warn` `credit_situation` at BCRA situation 3 or worse, `warn`
  `rejected_checks_unpaid` with unpaid rejected checks, else `pass`.
- Document checks: `fail` `document_missing` (required type absent), `document_unreadable` (intake
  rejected it) or the validator finding (`poder_expired`, `mandate_expired`, `mandate_order`,
  `barcode_mismatch`); `warn` for `shareholding_gap`, `capital_mismatch`, `barcode_unreadable`;
  `unverified` `extraction_unavailable` when the pipeline could not be reached; else `pass`.

Any source failure leaves a connector check `unverified` with `source_unavailable`; a result that
breaks its contract gives `source_error`. Hard facts that reject a case: `entity_not_found`,
`entity_inactive`, `apocryphal_listed`.

## Timers

Timers are columns, not a table: `check_runs.next_run_at` for re-checks. `TimersJob` (every second)
starts due re-checks as a new attempt with new connector tasks (a new idempotency key), and
completes pending connector tasks one minute past their deadline as `unavailable` with
`deadline_exceeded`, which the collector then applies like any outage. The worker holds its claim's
row lock until it completes a task, so skipping locked rows never races a running worker.

Re-check delays double from 15 minutes (`DOSSIER_RECHECK_BASE_SECONDS` overrides the base for demos)
while their sum stays within 24 hours: six re-checks at the default. A terminal case drops its
timers.

## Documents

`documents` holds the PDF bytes in Postgres (a prototype substitution for the evidence bucket,
ADR 0017), the declared type, SHA-256, size, extraction status (`pending`, `extracted`, `rejected`,
`failed`), the validation and the extraction, and attempt bookkeeping. `DocumentExtractionJob` (own
queue) claims a due document of a running submission, calls `POST /documents/validate` and then
`POST /documents/extract` outside any transaction under one deadline shorter than the claim lease,
and applies the answer under the submission lock unless a later claim superseded it. Answers for
another SHA-256 or type, or that break their schema, are retried with backoff; the fifth failure
marks the document `failed`. Extraction waits for the run, so expiry findings use the run's date.
A `type_mismatch` intake warning fails the document check; `unclassified` warns.

## Invariant checker

`InvariantCheckJob` (every five minutes) looks at every case in `processing`. A case is healthy if a
running check has an uncollected task or a pending document, or a check has a timer. Otherwise it
logs `stuck_case`, dispatches tasks for running connector checks that have none, advances the case
and stamps `repaired_at`; a case found stuck again after a repair logs `stuck_case_recurring` at
error level.
