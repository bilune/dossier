# submission-intake Specification

## Purpose

How clients create and read submissions: identifier validation, idempotent POST requests and the lifecycle states a submission can be in.

## Requirements

### Requirement: Create a submission

The API SHALL create a submission from `POST /v1/submissions` with `country_code` and `tax_id`, and an
optional `external_id`, owned by the caller's tenant, in status `pending`. The response SHALL carry
a prefixed ID (`sub_` followed by 32 hexadecimal characters).

#### Scenario: Valid CUIT

- **WHEN** a client posts `{"country_code": "ar", "tax_id": "30-79990001-3"}`
- **THEN** the API answers `201` with a submission in status `pending` whose `tax_id` is `30799900013`

### Requirement: Validate identifiers synchronously

For `country_code` `ar` the API SHALL accept a `tax_id` only if it has 11 digits (hyphens allowed)
and a valid mod-11 check digit. Invalid input SHALL answer `422` with an error code
`invalid_request` and one entry per offending field, and SHALL NOT create a submission. Only
supported country codes SHALL be accepted.

#### Scenario: Bad check digit

- **WHEN** a client posts a CUIT whose last digit does not match the mod-11 check digit
- **THEN** the API answers `422` with a field error `{"field": "tax_id", "code": "invalid_check_digit"}`

#### Scenario: Missing or malformed fields

- **WHEN** a client posts without `tax_id`, with a `tax_id` that is not 11 digits, or with an
  unsupported `country_code`
- **THEN** the API answers `422` with field errors `required`, `invalid_format` or
  `unsupported_country` for the matching fields

### Requirement: Idempotent POST requests

POST endpoints that create or change resources SHALL accept an `Idempotency-Key` header. The key and
the response SHALL be stored per tenant in the same transaction as the request's effect. A repeated
key with the same method, path and body SHALL replay the stored status and body without a new
effect; a repeated key with a different request SHALL answer `422` with code
`idempotency_key_reused`.

#### Scenario: Repeated key

- **WHEN** a client repeats `POST /v1/submissions` with the same body and `Idempotency-Key`
- **THEN** the API answers with the original status and body, and only one submission exists

#### Scenario: Key reused for a different request

- **WHEN** a client sends a different body with an `Idempotency-Key` it already used
- **THEN** the API answers `422` with code `idempotency_key_reused`

#### Scenario: Keys are per tenant

- **WHEN** two tenants send the same `Idempotency-Key`
- **THEN** each gets its own submission

### Requirement: Read a submission

The API SHALL return a submission of the caller's tenant from `GET /v1/submissions/{id}`. An unknown
ID, a malformed ID or the ID of another tenant's submission SHALL answer `404`.

#### Scenario: Own submission

- **WHEN** a client reads a submission it created
- **THEN** the API answers `200` with its ID, status, country code, tax ID and timestamps

#### Scenario: Another tenant's submission

- **WHEN** a client reads a submission created by another tenant
- **THEN** the API answers `404`

### Requirement: Submission lifecycle states

A submission's status SHALL be one of `pending`, `processing`, `needs_review`, `pending_rfi`,
`approved` or `rejected`, enforced by the database.

#### Scenario: Unknown status

- **WHEN** code writes a status outside the lifecycle
- **THEN** the database rejects the write

### Requirement: Declare beneficial owners

`POST /v1/submissions` SHALL accept an optional `declared_beneficial_owners` list of up to 20
persons with name and DNI, store it and return it on the submission. An empty list SHALL declare
that no person reaches the threshold; an absent list SHALL mean no declaration.

#### Scenario: Declaration stored

- **WHEN** a submission is created with two declared owners
- **THEN** `GET /v1/submissions/{id}` returns both

### Requirement: Applicant and customer-supplied evidence

`POST /v1/submissions` SHALL accept an optional `applicant` (DNI and name), `identity_verification`
(the customer's identity check result for a DNI) and `bank_account` (a titularity result for a CUIT),
store them and return them on the submission.

#### Scenario: Applicant stored

- **WHEN** a submission is created with an applicant and both evidence objects
- **THEN** `GET /v1/submissions/{id}` returns them

### Requirement: Request a policy

A submission MAY name a policy of its country's pack in `policy_id` when it is created; running it
SHALL pin that policy instead of the country's default. A policy the deployed pack does not have,
or one that auto-approves when the tenant is not enabled for auto-approve, SHALL answer `422` naming
the `policy_id` field; so SHALL a run whose policy left the pack after intake, or auto-approves for
a tenant no longer enabled, planning nothing.

#### Scenario: Auto-approve policy requested

- **WHEN** a client creates a submission with `policy_id` `pol_ar_auto_approve` and runs it
- **THEN** the submission is pinned to `pol_ar_auto_approve`

#### Scenario: Unknown policy

- **WHEN** a client creates a submission with `policy_id` `pol_ar_missing`
- **THEN** the API answers `422` with the field `policy_id`

#### Scenario: Auto-approve not enabled for the tenant

- **WHEN** a tenant not enabled for auto-approve requests `pol_ar_auto_approve`
- **THEN** the API answers `422` with the field `policy_id` and code `auto_approve_not_enabled`
