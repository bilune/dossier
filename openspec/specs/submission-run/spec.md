# submission-run Specification

## Purpose

How a submission is run: dispatching connector work for its checks, collecting results into facts with provenance, evaluating checks and reaching a status.

## Requirements

### Requirement: Run a pending submission

`POST /v1/submissions/{id}/run` SHALL move a pending submission of the caller's tenant to
`processing`, pin its policy and pack version, and plan its checks in the same transaction, then
answer `202` with the submission. Any other status SHALL answer `409` with code `invalid_status`
and plan nothing. The endpoint SHALL honour `Idempotency-Key`.

#### Scenario: Run starts

- **WHEN** a client runs a pending submission
- **THEN** the API answers `202` with status `processing` and a pending `entity.tax_status` task
  exists for its CUIT

#### Scenario: Run twice

- **WHEN** a client runs a submission that is already processing
- **THEN** the API answers `409` and no task is dispatched again

### Requirement: Collect results into facts with provenance

When a connector task linked to a check run is completed, the collector SHALL store each fact of its
result with the subject, field, value, scope, source connector and the SHA-256 of the snapshot it
came from, and SHALL collect each task exactly once. A result that breaks
`contracts/schemas/connector_result.json` SHALL produce no facts.

#### Scenario: Constancia result

- **WHEN** the worker completes the task with an `entity.status` fact from the ARCA constancia
- **THEN** a public fact with that value and its snapshot reference is stored and the check run's
  evidence points at it

### Requirement: Evaluate the check and finish the run

When every input of a running check is settled the check SHALL be evaluated by the rule pack and its
inputs stored, and once every check of a case in `processing` or `needs_review` is completed the case
SHALL be decided by the rule pack and the decision recorded. Facts, outcome, decision and status
change SHALL commit together. A decision whose inputs did not change SHALL change nothing.

#### Scenario: Active business

- **WHEN** every check is completed, none failed on a hard fact, nothing is left to ask the applicant and auto-approve is off
- **THEN** the submission moves to `needs_review`

#### Scenario: Unknown business

- **WHEN** the constancia reports the CUIT as not found
- **THEN** `business_existence` fails with `entity_not_found` and the submission moves to `rejected`

#### Scenario: Source down

- **WHEN** the tax status task completes as `unavailable`
- **THEN** the check is `unverified` with `source_unavailable` and the case still reaches a status

#### Scenario: Recovery with auto-approve

- **WHEN** auto-approve is enabled, every other condition holds and the re-check finds the CUIT active
- **THEN** the submission moves from `needs_review` to `approved`

### Requirement: One trace per run

The run SHALL start a `verification.run` span, store its W3C trace context in the connector task,
and the worker's span and the collector's span SHALL continue that trace.

#### Scenario: Trace across web, worker and job

- **WHEN** a submission is run, its task completed and collected
- **THEN** the run span, the task's `traceparent` and the collector span share one trace ID

### Requirement: Facts reference an indexed snapshot

The collector SHALL record each snapshot of a trusted result in `source_snapshots` (one row per
SHA-256, with connector, version, operation, content type, `blob_key` and fetch time) in the same
transaction as the facts, and every fact's `snapshot_sha256` SHALL reference such a row.

#### Scenario: Snapshot indexed once

- **WHEN** two tasks return the same snapshot
- **THEN** `source_snapshots` holds one row for it and both tasks' facts reference it

### Requirement: Plan checks from the policy and the country pack

The run SHALL create one check run per connector check of the policy with one connector task per
input of the check's pack definition, and one document check per required document type and per
optional type with an upload. Task idempotency keys SHALL include the check attempt.

#### Scenario: Default Argentine plan

- **WHEN** a submission with an uploaded poder is run under `pol_ar_default`
- **THEN** it has the four connector checks, the four required document checks and
  `document_poder`, and five connector tasks

### Requirement: Evaluate document checks from extractions

A document check SHALL `fail` with `document_missing` when a required type has no upload, with
`document_unreadable` when intake rejected it, or with a blocking validator finding; SHALL `warn`
on a non-blocking finding; SHALL be `unverified` with `extraction_unavailable` when extraction
failed; and SHALL `pass` otherwise.

#### Scenario: Expired poder

- **WHEN** the poder's extraction carries the finding `poder_expired`
- **THEN** `document_poder` fails with `poder_expired`

#### Scenario: Missing acta

- **WHEN** the submission is run without an acta
- **THEN** `document_acta_designacion_autoridades` fails with `document_missing`

### Requirement: Explicit case state machine

Submission statuses SHALL change only along the allowed transitions (`pending` to `processing`;
`processing` to any decision; `needs_review` to `pending_rfi`, `approved` or `rejected`;
`pending_rfi` to `processing` or `needs_review`); any other change SHALL raise and change nothing.
A transition to the current status SHALL be a no-op.

#### Scenario: Leaving a terminal status

- **WHEN** code moves a rejected submission to `processing`
- **THEN** it raises and the status and outbox are unchanged

### Requirement: Re-check after a source outage

A check `unverified` with `source_unavailable` SHALL get a re-check timer with delays doubling from
15 minutes while their sum stays within 24 hours. A due timer SHALL start a new attempt with new
connector tasks, and its result SHALL re-decide the case and emit `submission.status_updated` if
the status changes. A terminal case SHALL drop its timers.

#### Scenario: Outage then recovery

- **WHEN** ARCA is unavailable on the first attempt and answers active on the re-check
- **THEN** the case goes to `needs_review` with a timer, and after the re-check
  `business_existence` passes on attempt 2

#### Scenario: Budget exhausted

- **WHEN** the sixth re-check still finds the source unavailable
- **THEN** no further timer is set and the check stays `unverified`

### Requirement: Overdue connector tasks complete as unavailable

A pending connector task still unclaimed one minute past its deadline SHALL be completed as
`unavailable` with `deadline_exceeded` and then collected like any other result.

#### Scenario: Worker down

- **WHEN** no worker claims a task before its deadline passes
- **THEN** the task completes as `unavailable` and its check is `unverified` with a re-check timer

### Requirement: No case stuck in processing

Every case in `processing` SHALL have an uncollected task, a pending document or a timer, and every
case in `pending_rfi` SHALL have an open RFI. A periodic checker SHALL repair a case in `processing`
by dispatching missing tasks and advancing it, and SHALL move a case in `pending_rfi` without an open
RFI to `needs_review`. It SHALL report at error level a case found stuck again after a repair.

#### Scenario: Settled but undecided case

- **WHEN** a case in `processing` has every check completed but was never decided
- **THEN** the checker decides it and records the repair

#### Scenario: Waiting on nothing

- **WHEN** a case is in `pending_rfi` without an open RFI
- **THEN** the checker moves it to `needs_review`

### Requirement: List a submission's checks

`GET /v1/submissions/{id}/checks` SHALL return the submission's check runs with code, state,
outcome, reason code, attempt and next re-check time, and `404` for another tenant's submission.

#### Scenario: Checks after a run

- **WHEN** a client lists the checks of a running submission
- **THEN** every planned check appears with state `running` or `completed`

### Requirement: Derived checks wait for their documents

A check that reads document types SHALL be planned `pending` and SHALL start, resolving and
dispatching its inputs, once none of its document types has a pending upload. It SHALL be evaluated
from signals its derivation computes, captured with its inputs. An RFI answer bringing one of its
types SHALL return it to `pending` with a new attempt.

#### Scenario: Register still extracting

- **WHEN** the run starts while the share register is pending extraction
- **THEN** `ownership` stays `pending` until the register settles, then completes

#### Scenario: New register in an RFI answer

- **WHEN** an RFI is answered with a new share register
- **THEN** `ownership` runs again on the new register

### Requirement: Person subjects

The planner SHALL resolve the subjects `applicant.igj_officer` (the applicant's DNI, only when IGJ
must corroborate them as an officer in force), `case.entity_name`, `case.people` and
`case.people_with_dni` from the documents the case accepted, asking each distinct identifier set
once, and SHALL merge the tasks of one capability into one input whose outcome is the worst of
theirs.

#### Scenario: Screening every person

- **WHEN** `watchlists` starts on a case with three people
- **THEN** it dispatches one PEP task per person and one sanctions task per person plus the company name

#### Scenario: IGJ only when it must corroborate

- **WHEN** the applicant is an attorney, or a manager in force of a company registered in CABA
- **THEN** IGJ is not asked about the attorney, and is asked about the manager
