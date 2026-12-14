Issue: #6

# Proposal

## Why

Clients cannot submit a company for verification yet.

## What Changes

- `POST /v1/submissions` with `country_code`, `tax_id` and an optional `external_id`. For `ar` the
  tax ID is a CUIT, validated synchronously (format and mod-11 check digit); invalid input answers
  `422` with field errors, valid input `201` with a `pending` submission.
- An `Idempotency-Key` header on POST endpoints: a repeated key with the same request replays the
  stored response, with a different request it answers `422`. Keys and responses are stored per
  tenant in the same transaction as the effect.
- `GET /v1/submissions/{id}` with prefixed IDs (`sub_...`); IDs of other tenants answer `404`.
- The case model gets its lifecycle constraint: `status` is one of `pending`, `processing`,
  `needs_review`, `pending_rfi`, `approved`, `rejected`, enforced in the database.
- The OpenAPI document gains both operations and field-level errors.

Out of scope: running a submission (#7), webhooks (#8), `business` and `applicant` objects, policies,
CUIT prefix vs entity type, per-account country enablement.

## Capabilities

### New Capabilities

- `submission-intake`: creating and reading submissions, identifier validation, idempotent POSTs.

### Modified Capabilities

None.

## Impact

New migration and model changes in `apps/web`, `contracts/openapi/v1.yaml`, `db/grants.sql`.
