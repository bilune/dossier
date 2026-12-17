Issue: #18

# Proposal

## Why

Uploaded documents are not checked or typed.

## What Changes

- The document pipeline service answers `POST /documents/validate` with a PDF body and an optional
  `declared_type`, returning a `DocumentValidation` (new JSON Schema in `contracts/schemas`): the
  file's SHA-256, `accepted` or `rejected`, page count, classified type and confidence, and errors and
  warnings that each carry a code and an actionable message.
- Instant validation: PDF only, at most 20 MB and 100 pages, not encrypted, parseable, and every
  page legible (a text layer of at least 40 characters, or a scan of at least 150 dpi).
- Classification: one LLM task (`classify@1`) over the first 2,000 characters, answering a type from
  the Argentine vocabulary and a confidence; answers outside the vocabulary or under 0.5 become
  `unknown` with an `unclassified` warning; a declared type that differs gives `type_mismatch`.
- The fake provider answers `classify` with a deterministic reader of document titles; a recording
  provider writes cassettes that the replay provider serves, and `DOSSIER_LLM_MODE` picks `fake` or
  `replay`.

## Capabilities

### New Capabilities

- `document-intake`: instant validation and classification of uploads.

### Modified Capabilities

- `llm-gateway`: recording completions for replay.

## Impact

`python/src/dossier/docpipe`, `python/src/dossier/llm/replay.py`, settings,
`contracts/schemas/document_validation.json` and its generated model.
