## ADDED Requirements

### Requirement: Spans redacted before export

The web application SHALL mask CUIT, CUIL and DNI numbers in span names, attributes and events and
SHALL replace URL query strings before spans leave the process; the document pipeline and workers
SHALL put no identifiers or names on spans.

#### Scenario: A query names a person

- **WHEN** a request to `/v1/persons/ar.dni:90000001/roles?name=JUAN+CARLOS+PEREYRA` is traced
- **THEN** no exported span contains the DNI or the name

#### Scenario: A case runs

- **WHEN** a submission runs and its documents are extracted
- **THEN** no exported span contains the company's CUIT or its officers' DNIs or names
