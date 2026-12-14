Issue: #27

# Proposal

## Why

A regulated customer needs a document to keep in its compliance file for each company it onboards,
and there is none: the case data is only reachable through the API and the console.

## What Changes

- `GET /v1/submissions/{id}/report` returns a printable HTML report in Spanish for a decided case:
  the company's verified data, officers, owners and attorneys, beneficial owners, every check with
  outcome and evidence citations, the decision history, and the rule pack and policy versions.
- Every statement cites its source (connector and snapshot digest, or document and page) and time;
  a document fact cites the time its document was extracted.
- Only verified data appears: a field whose sources disagree is listed by name and left out;
  beneficial owners appear only when the ownership check passed.
- The template texts live in the country pack (`country_packs/ar/report/es-AR.yml`).
- The review console links to the same report.

## Capabilities

### New Capabilities

- `verification-report`: the printable report of a case.

### Modified Capabilities

None.

## Impact

`apps/web` (report service, template, API and console routes), `country_packs/ar`,
`contracts/openapi/v1.yaml`.
