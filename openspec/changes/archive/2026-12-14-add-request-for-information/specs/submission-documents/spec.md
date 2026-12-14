## MODIFIED Requirements

### Requirement: Upload a document

`POST /v1/submissions/{id}/documents?document_type=<type>` SHALL store an `application/pdf` body of
1 byte to 20 MB for a submission of the caller's tenant in `pending` or `pending_rfi` and answer `201` with the document
(`doc_` ID, type, status `pending`, SHA-256, size). Other media types SHALL answer `415`, an
unknown type or a bad size `422`, any other status `409`. It SHALL honour `Idempotency-Key`.

#### Scenario: Upload an estatuto

- **WHEN** a client uploads a PDF as `estatuto` to a pending submission
- **THEN** the API answers `201` with status `pending` and the document's SHA-256

#### Scenario: Not a PDF

- **WHEN** a client uploads with content type `image/png`
- **THEN** the API answers `415` and stores nothing
