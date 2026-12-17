Issue: #26

# Proposal

## Why

Cases in `needs_review` wait for a person, but there is no screen to work them and no way to record
what that person decided. The evidence behind each check is stored but cannot be opened.

## What Changes

- A server-rendered review console under `/console`: sign-in with a tenant API key and the
  reviewer's name, a case list by status, and a case page with checks, the reasons behind them,
  evidence, the ownership graph and the timeline.
- Click-to-source: every fact and document a check cites opens its source; a document fact shows
  the page text with its span highlighted, next to the PDF.
- Reviewer actions on a case in `needs_review`: approve or reject with a reason, or request
  information for chosen checks. Each action is an append-only `reviews` row and changes the status
  in the same transaction.
- `PUT /v1/submissions/{id}/status` records the same approve or reject decision through the API.
- `GET /v1/submissions/{id}/history` lists reviews as `review` events.
- The document pipeline answers `POST /documents/pages` with the text of each page, the text spans
  are offsets into.

## Capabilities

### New Capabilities

- `review-console`: reviewer screens, click-to-source and recorded reviewer decisions.

### Modified Capabilities

- `query-api`: the case history includes reviews.

## Impact

`apps/web` (console controllers and views, `reviews` table, API endpoint), `contracts/openapi/v1.yaml`,
`python/src/dossier/docpipe` (page text endpoint).
