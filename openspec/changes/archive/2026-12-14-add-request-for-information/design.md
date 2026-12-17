# Design

## Opening

`RulePack#decide` gains `rfi_allowed:`. When the outcome would be `needs_review` and there are RFI
items, the result is `pending_rfi` with those items. A hard fact still rejects. The decision records
`rfi_allowed`, so a replay gives the same outcome.

`rfi_allowed` means the case has had fewer RFIs than the policy's `rfi.max_rounds`. This keeps an
applicant who sends the same bad document twice from looping, and leaves the case to an analyst
afterwards.

`SubmissionRun.decide!` opens the RFI before the transition, so the `submission.status_updated`
event already carries it. RFI items come from the rule pack's RFI messages (`RulePack#rfi_item`).

An analyst opens an RFI with `Rfi.open!(submission, checks:, opened_by: "analyst")`. This works only
in `needs_review`, and every chosen check must have an RFI message for its reason code. The analyst
console that calls it comes later.

`expires_at` is the opening time plus `rfi.expires_in_days`. A partial unique index keeps one open
RFI per submission.

## Answering

`POST /v1/submissions/{id}/rfi_responses` takes `{ "document_ids": [...] }`. Every listed document
must belong to the submission, have been uploaded after the RFI opened, be of a type the RFI asked
for, and be the latest upload of its type unless the type allows several (DNIs). Otherwise the
endpoint answers `422`. A case not in `pending_rfi` answers `409`, and so does an answer past the
deadline, which expires the RFI under the same lock.

DNIs uploaded before the RFI opened that fail when evaluated alone are set aside
(`documents.superseded_at`) when the answer brings new DNIs, so a corrected DNI replaces the bad
one; DNIs that pass or only warn, and later uploads, still count.

Under the submission lock, the request:

1. marks the RFI `answered` with the document IDs;
2. restarts the document check of each answered type;
3. moves the case to `processing`;
4. advances it.

The request only writes rows, as `start!` does (ADR 0020). Checks of other types and connector
checks keep their outcomes, so "only the affected checks re-run". Extraction already runs for
uploads while the case is in `pending_rfi`, because the job claims documents of any started
submission.

## Expiry and invariants

`TimersJob` locks each open RFI past `expires_at`, marks it `expired` and moves the case from
`pending_rfi` to `needs_review`. Re-check timers keep firing while a case waits in `pending_rfi`;
their results are stored, and the case is decided once the RFI is answered.

`SubmissionRun.stuck?` is true for a case in `pending_rfi` without an open RFI. `repair!` moves that
case to `needs_review`.

## API

`Submission.rfi` is the open RFI (`id`, `items`, `expires_at`) in `pending_rfi`, `null` otherwise;
it is required only in `pending_rfi`, because stored payloads from before RFIs are replayed
unchanged.
`GET /v1/submissions/{id}` takes a share lock so the status and the RFI agree. Each item has `code`,
`check`, `document_type` and `message`. `dossier_api` gains `SELECT, INSERT, UPDATE` on `rfis`.
