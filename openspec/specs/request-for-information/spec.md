# request-for-information Specification

## Purpose

How a case asks the applicant for missing or invalid information, resumes when it is answered and goes to review when it is not.

## Requirements

### Requirement: Open an RFI

A decision with RFI items, no hard fact and RFI rounds left under the policy SHALL be `pending_rfi`.
The run SHALL open an RFI with those items and an expiry from the policy, then move the case to
`pending_rfi`, so `submission.status_updated` carries the RFI. An analyst SHALL be able to open one
on a case in `needs_review`. A case SHALL have at most one open RFI.

#### Scenario: Expired poder

- **WHEN** a run completes with `document_poder` failing on `poder_expired` and no hard fact
- **THEN** the case moves to `pending_rfi`, and the webhook carries item `rfi.poder_expired`

#### Scenario: Rounds exhausted

- **WHEN** the case has already had the policy's maximum number of RFIs
- **THEN** the decision is `needs_review`

### Requirement: Answer an RFI

`POST /v1/submissions/{id}/rfi_responses` SHALL answer the open RFI with documents of requested
types uploaded after it opened, each the latest of its type unless the type allows several. It
SHALL set aside earlier DNIs that fail on their own, restart only those types' checks and return the
case to `processing`. It SHALL answer `409` outside `pending_rfi` or past the deadline (expiring the
RFI), and `422` for any other document.

#### Scenario: New poder

- **WHEN** the client uploads a valid poder and answers with its ID
- **THEN** only `document_poder` runs again, and the case is decided again

#### Scenario: Corrected DNI

- **WHEN** one of two DNIs failed and the answer brings a valid replacement
- **THEN** the failed DNI is set aside, the other is kept, and `document_dni` passes

### Requirement: Expire an RFI

An open RFI past its expiry SHALL be marked `expired`, and the case SHALL move to `needs_review`.

#### Scenario: No answer

- **WHEN** the expiry passes without an answer
- **THEN** the RFI is `expired` and the case is in `needs_review`
