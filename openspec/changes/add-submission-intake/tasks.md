# Tasks

## 1. Model

- [ ] 1.1 Submission columns (`tax_id`, `external_id`), status check constraint, CUIT validation in `Legajo::Cuit`
- [ ] 1.2 Idempotency keys table with row-level security and grants

## 2. API

- [ ] 2.1 OpenAPI operations for create and read, with field-level errors
- [ ] 2.2 `POST /v1/submissions` and `GET /v1/submissions/{id}` with prefixed IDs
- [ ] 2.3 `Idempotency-Key` handling for POST endpoints

## 3. Verification

- [ ] 3.1 Request specs for every scenario, validated against the OpenAPI document; `make check` passes
