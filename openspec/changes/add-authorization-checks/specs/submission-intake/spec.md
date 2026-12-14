## ADDED Requirements

### Requirement: Applicant and customer-supplied evidence

`POST /v1/submissions` SHALL accept an optional `applicant` (DNI and name), `identity_verification`
(the customer's identity check result for a DNI) and `bank_account` (a titularity result for a CUIT),
store them and return them on the submission.

#### Scenario: Applicant stored

- **WHEN** a submission is created with an applicant and both evidence objects
- **THEN** `GET /v1/submissions/{id}` returns them
