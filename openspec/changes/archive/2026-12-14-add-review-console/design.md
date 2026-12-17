# Design

## Access

The console is plain Rails views with Turbo, no client-side application. A reviewer signs in with
an API key of the tenant and a display name; the session keeps the key's ID and the name, and every
request checks the key is still active. Each console action runs inside `Dossier::TenantScope`, so
row-level security limits it to the tenant exactly as the API is limited. Signing out clears the
session.

## Reviews

`reviews` is append-only: `action` (`approve`, `reject`, `request_information`), a required
`reason`, the `reviewer` name, the `channel` (`console` or `api`), the previous status and, for a
request, the RFI it opened. `Review.record!` locks the submission, refuses any status other than
`needs_review`, writes the row and transitions in the same transaction, so the
`submission.status_updated` event and the review commit together. Approving or rejecting clears
pending re-check timers, as an automatic final decision does. A request for information goes through
`Rfi.open_for_checks!`, which opens the RFI before the case moves to `pending_rfi`.

The API's `PUT /v1/submissions/{id}/status` takes `{status, reason, reviewer?}` with `status` in
`approved` or `rejected` and answers `409` when the case is not in `needs_review`.

## Case page

- Checks with outcome, reason code, attempt and pending re-check, the decision's blockers, and each
  derived check's `evaluated_inputs.signals` as the reasons behind it.
- Evidence: every fact and document cited by a check (`evidence_refs`), linked to its source.
- Ownership: the entity's current relationships from `EntityRelationships`, corporate owners
  followed to depth 3, with direct and indirect percentages.
- Timeline: the history serializer's events, reviews included.

## Click-to-source

A connector fact shows its source, observation time, confidence and the snapshot it cites
(connector, operation, fetch time, SHA-256). A document fact opens the document page at the cited
span: the console asks the document pipeline for the page texts (`POST /documents/pages`, the same
text extraction spans are measured on) and highlights `start..end`. The PDF itself is served inline
and linked at the cited page. When the pipeline cannot be reached the page shows the PDF link only.
