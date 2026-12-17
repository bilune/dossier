Issue: #19

# Proposal

## Why

Document facts cannot be read.

## What Changes

- Extraction schemas, versioned per type (`constancia_inscripcion_arca@1`, `dni@1`, `estatuto@1`,
  `acta_designacion_autoridades@1`): scalar fields and lists (the acta's officers), each typed as
  text, date, integer, CUIT, digits or legal form.
- One LLM task per document (`extract`), keyed by document SHA-256, type and schema version. The
  model answers each field with a canonical value, the page and a verbatim quote.
- A deterministic grounding verifier locates each quote on its cited page (whitespace-insensitive),
  records the span, and keeps the value only when it is derivable from the quote (dates, Spanish
  numbers, identifier digits, legal-form names); otherwise the field is `rejected` with a reason,
  never passed on.
- Argentine validators: CUIT and CUIL mod-11, DNI digits, mandate start before end, capital equal
  to shares times par value, and on the DNI the PDF417 barcode decoded and compared with the text.
- `POST /documents/extract?document_type=...` returns a `DocumentExtraction` (new JSON Schema).
- The fake provider answers `extract` with deterministic readers of the synthetic wordings.

## Capabilities

### New Capabilities

- `document-extraction`: grounded extraction and validation of document fields.

## Impact

`python/src/dossier/docpipe`, `contracts/schemas/document_extraction.json` and its generated model.
