## MODIFIED Requirements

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

### Requirement: Evaluate the check and finish the run

When every input of a running check is settled the check SHALL be evaluated, and once every check of
a case in `processing` or `needs_review` is completed the case SHALL be decided: `rejected` when a
check failed on a hard fact (`entity_not_found`, `entity_inactive`, `apocryphal_listed`), else
`needs_review`. Facts, outcome and status change SHALL commit together.

#### Scenario: Active business

- **WHEN** every check is completed and none failed on a hard fact
- **THEN** the submission moves to `needs_review`

#### Scenario: Unknown business

- **WHEN** the constancia reports the CUIT as not found
- **THEN** `business_existence` fails with `entity_not_found` and the submission moves to `rejected`

#### Scenario: Source down

- **WHEN** the tax status task completes as `unavailable`
- **THEN** the check is `unverified` with `source_unavailable` and the case still reaches a status

## ADDED Requirements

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

Every case in `processing` SHALL have an uncollected task, a pending document or a timer. A periodic
checker SHALL repair a case without any by dispatching missing tasks and advancing it, and SHALL
report at error level a case found stuck again after a repair.

#### Scenario: Settled but undecided case

- **WHEN** a case in `processing` has every check completed but was never decided
- **THEN** the checker decides it and records the repair

### Requirement: List a submission's checks

`GET /v1/submissions/{id}/checks` SHALL return the submission's check runs with code, state,
outcome, reason code, attempt and next re-check time, and `404` for another tenant's submission.

#### Scenario: Checks after a run

- **WHEN** a client lists the checks of a running submission
- **THEN** every planned check appears with state `running` or `completed`
