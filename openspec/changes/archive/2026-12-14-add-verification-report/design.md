# Design

`VerificationReport` reads a `CaseFile` (the console's case reader) inside the tenant scope and
renders `reports/show` with a standalone layout: inline print styles, A4 pages, no scripts, so the
file can be saved and printed as is.

## Verified data

- Company fields come from the entity profile. A field is reported when it has a label in the pack's
  report texts and its sources agree; each value lists every fact behind it. A field whose sources
  disagree is named in a closing note without its values.
- Officers, owners and attorneys are the current relationships (latest listing per source), with
  corporate owners followed to depth 3; each row cites its fact.
- Beneficial owners come from the ownership check's recorded signals, only when that check passed,
  citing the documents the check read.
- Checks list outcome, reason code and their `evidence_refs`, resolved to facts and documents.

## Citations

A connector fact cites the source's name, the observation time and the first 16 hex digits of its
snapshot SHA-256. A document fact cites the document type, its public ID and the page of its span.

## Availability

The report exists once a case has a decision; before that the API answers `409 not_decided`. The
case status, rule pack, pack version, policy and the latest decision's inputs digest head and close
the report.
