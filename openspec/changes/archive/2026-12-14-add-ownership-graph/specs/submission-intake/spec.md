## ADDED Requirements

### Requirement: Declare beneficial owners

`POST /v1/submissions` SHALL accept an optional `declared_beneficial_owners` list of up to 20
persons with name and DNI, store it and return it on the submission. An empty list SHALL declare
that no person reaches the threshold; an absent list SHALL mean no declaration.

#### Scenario: Declaration stored

- **WHEN** a submission is created with two declared owners
- **THEN** `GET /v1/submissions/{id}` returns both
