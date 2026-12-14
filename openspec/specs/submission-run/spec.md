# submission-run Specification

## Purpose

How a submission is run: dispatching connector work for its checks, collecting results into facts with provenance, evaluating checks and reaching a status.

## Requirements

### Requirement: Run a pending submission

`POST /v1/submissions/{id}/run` SHALL move a pending submission of the caller's tenant to
`processing`, create its `business_existence` check run and dispatch one `entity.tax_status`
connector task for its CUIT, in the same transaction, and answer `202` with the submission. A
submission in any other status SHALL answer `409` with code `invalid_status` and dispatch nothing.
The endpoint SHALL honour `Idempotency-Key`.

#### Scenario: Run starts

- **WHEN** a client runs a pending submission
- **THEN** the API answers `202` with status `processing` and one pending `entity.tax_status` task exists

#### Scenario: Run twice

- **WHEN** a client runs a submission that is already processing
- **THEN** the API answers `409` and no second task is dispatched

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

The collector SHALL evaluate `business_existence` from the task outcome and the `entity.status`
fact: `pass` for an active CUIT; `fail` with `entity_not_found` or `entity_inactive`; otherwise
`unverified` with `source_unavailable`, `status_unknown` or `source_error`. When every check run of
the submission is completed, the submission SHALL move to `rejected` if a check failed and to
`needs_review` otherwise, in the same transaction as the facts and the check outcome.

#### Scenario: Active business

- **WHEN** the constancia reports the CUIT as active
- **THEN** the check passes and the submission moves to `needs_review`

#### Scenario: Unknown business

- **WHEN** the constancia reports the CUIT as not found
- **THEN** the check fails with `entity_not_found` and the submission moves to `rejected`

#### Scenario: Source down

- **WHEN** the task completes as `unavailable`
- **THEN** the check is `unverified` with `source_unavailable` and the submission moves to `needs_review`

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
