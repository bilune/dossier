# submission-documents Specification

## Purpose

How documents are uploaded to a submission and extracted through the document pipeline before its checks evaluate them.

## Requirements

### Requirement: Upload a document

`POST /v1/submissions/{id}/documents?document_type=<type>` SHALL store an `application/pdf` body of
1 byte to 20 MB for a pending submission of the caller's tenant and answer `201` with the document
(`doc_` ID, type, status `pending`, SHA-256, size). Other media types SHALL answer `415`, an
unknown type or a bad size `422`, any other status `409`. It SHALL honour `Idempotency-Key`.

#### Scenario: Upload an estatuto

- **WHEN** a client uploads a PDF as `estatuto` to a pending submission
- **THEN** the API answers `201` with status `pending` and the document's SHA-256

#### Scenario: Not a PDF

- **WHEN** a client uploads with content type `image/png`
- **THEN** the API answers `415` and stores nothing

### Requirement: Extract uploaded documents

An owner-run job SHALL send each pending document to the document pipeline with its declared type
and today's date, and store a schema-valid extraction for the same SHA-256 (`extracted`) or the
intake rejection (`rejected`). Failures SHALL be retried with backoff and the fifth SHALL mark the
document `failed`. Each application SHALL advance the case.

#### Scenario: Extraction stored

- **WHEN** the pipeline answers a valid extraction for a pending document
- **THEN** the document is `extracted` with that extraction

#### Scenario: Pipeline down

- **WHEN** the pipeline cannot be reached five times for a document
- **THEN** the document is `failed` and its check is `unverified` with `extraction_unavailable`
