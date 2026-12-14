Issue: #34

# Proposal

## Why

A case with a fixable gap, such as a missing or expired document, can only go to an analyst. It
cannot ask the applicant for the document and continue.

## What Changes

- RFIs (`rfis`): items, who opened it (a rule or an analyst), status (`open`, `answered`,
  `expired`), expiry time. A case has at most one open RFI.
- Opening by a rule: when the rule pack's decision has RFI items, nothing failed on a hard fact and
  the policy's RFI rounds are not exhausted, the decision is `pending_rfi`. The run opens the RFI and
  moves the case to `pending_rfi`. Opening by an analyst: a service opens an RFI on a case in
  `needs_review` for chosen checks.
- `submission.status_updated` and `GET /v1/submissions/{id}` carry the open RFI.
- Documents can be uploaded while the case is in `pending_rfi`.
- `POST /v1/submissions/{id}/rfi_responses` with document IDs answers the RFI. Only the checks for
  those document types restart, and the case returns to `processing`.
- The timers job expires an RFI past its deadline and routes the case to `needs_review`. The
  invariant checker repairs a case in `pending_rfi` with no open RFI.
- Policy `pol_ar_default` gets `rfi.max_rounds` (2) and `rfi.expires_in_days` (7).

Out of scope: correcting `business` or `applicant` fields in a response (there are no such fields
yet), the analyst console, and LLM-written RFI wording.

## Capabilities

### New Capabilities

- `request-for-information`: opening, answering and expiring RFIs.

### Modified Capabilities

- `submission-run`: the decision can be `pending_rfi`, and the invariants cover cases waiting on an
  RFI.
- `submission-documents`: uploads are accepted in `pending_rfi`.
- `decision-engine`: the decider can return `pending_rfi` and records whether RFIs were allowed.

## Impact

`apps/web` (migration, `Rfi` model, run and decider, timers, invariant checker, controllers),
`contracts/openapi/v1.yaml` (rfi responses endpoint, `rfi` on Submission), `country_packs/ar`
(policy).
