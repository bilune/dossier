# Tasks

## 1. RFIs

- [ ] 1.1 Migration: `rfis` with row-level security and grants, `decisions.rfi_allowed`; policy RFI settings
- [ ] 1.2 Rule pack decides `pending_rfi`; the run opens the RFI; analysts open one from `needs_review`
- [ ] 1.3 Uploads in `pending_rfi`; `POST /v1/submissions/{id}/rfi_responses`; `rfi` on Submission; OpenAPI
- [ ] 1.4 RFI expiry in the timers job; invariant for `pending_rfi`

## 2. Verification

- [ ] 2.1 Specs: opening, webhook, rounds, answer re-running only affected checks, expiry, invariant; `make check` passes
