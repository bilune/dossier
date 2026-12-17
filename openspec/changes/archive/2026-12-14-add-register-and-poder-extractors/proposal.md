Issue: #33

# Proposal

## Why

Shareholdings and representation powers in registro de accionistas and poder documents cannot be
read.

## What Changes

- Extraction schemas `registro_acciones@1` (legal name, total shares, holders with name, id type,
  id, share class, shares and percentage) and `poder@1` (grantor and CUIT, grant date, notary,
  signer, attorneys, powers, acting mode, validity), on the existing grounded pipeline.
- Two value kinds: `percentage` (decimal, Argentine notation) and `power` (a value of the powers
  vocabulary, grounded by its standard wording in the quote).
- Validators: holders' percentages that do not sum to 100%, or shares that do not sum to the total
  issued, raise `shareholding_gap`; a poder whose validity ended before the reference date raises
  `poder_expired`. A poder granted for an indefinite term has no `valid_until`.
- The fake provider reads both wordings of each synthetic document.

## Capabilities

### Modified Capabilities

- `document-extraction`: covers registro de accionistas and poder.

## Impact

`python/src/dossier/docpipe`, `contracts/schemas/document_extraction.json` (two finding codes) and
its generated model.
