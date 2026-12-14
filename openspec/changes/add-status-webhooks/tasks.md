# Tasks

## 1. Outbox

- [ ] 1.1 `outbox_events`, `webhook_endpoints` and `webhook_deliveries` with row-level security and grants
- [ ] 1.2 Submission writes `submission.created` and `submission.status_updated` in the same transaction
- [ ] 1.3 ADR 0020 and a spec proving the API role cannot touch Solid Queue tables

## 2. Delivery

- [ ] 2.1 Endpoint registration with a one-time secret
- [ ] 2.2 Recurring dispatcher: fan-out, leased claim, signed POST, backoff, failure after 10 attempts
- [ ] 2.3 Replay endpoint

## 3. Verification

- [ ] 3.1 OpenAPI operations and webhook payload schema; request and job specs for every scenario; `make check` passes
