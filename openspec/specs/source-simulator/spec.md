# source-simulator Specification

## Purpose

How the local simulator stands in for external sources, including the failures connectors must handle.

## Requirements

### Requirement: Simulated WSAA trusts only configured certificates

The simulator SHALL issue a ticket only for a login ticket request whose CMS carries a trusted
certificate and whose time window contains the current time.

#### Scenario: Untrusted certificate

- **WHEN** the CMS is signed with a certificate the simulator does not trust
- **THEN** `loginCms` answers with a SOAP fault `cms.cert.untrusted`

### Requirement: Simulated constancia serves synthetic taxpayers

The simulator SHALL answer `getPersona_v2` only with a valid ticket, from a fixed synthetic dataset,
and `dummy` without a ticket.

#### Scenario: Unknown CUIT

- **WHEN** the CUIT is valid but not in the dataset
- **THEN** the answer carries `errorConstancia`

### Requirement: Failure injection

`POST /_control/inject` SHALL make calls to a service fail as unavailable, rate limited, with a SOAP
fault or with a malformed body, for the next `count` calls, for `seconds` seconds, or until cleared
when neither is given. `POST /_control/clear` SHALL clear one service's injection and
`POST /_control/reset` every injection.

#### Scenario: One injected failure

- **WHEN** one `unavailable` failure is injected for `constancia`
- **THEN** the next call answers 503 and the following one succeeds

#### Scenario: Outage that recovers

- **WHEN** an `unavailable` failure is injected for `constancia` for 60 seconds
- **THEN** every call in those 60 seconds answers 503 and calls after them succeed

#### Scenario: Open-ended outage

- **WHEN** a failure is injected without `count` or `seconds`
- **THEN** calls fail until `POST /_control/clear` names the service

### Requirement: Simulated padrón A13 serves synthetic people

The simulator SHALL answer A13's `getIdPersonaListByDocumento` and `getPersona` only with a valid
`ws_sr_padron_a13` ticket, from the synthetic people dataset, answer `dummy` without a ticket, and
answer an unknown DNI or key with a "No existe persona" SOAP fault. Its failures are injected under
service `a13`.

#### Scenario: Unknown key

- **WHEN** `getPersona` asks for a valid CUIL that is not in the dataset
- **THEN** the answer is a SOAP fault "No existe persona con ese Id"

### Requirement: Simulated wsapoc serves the apócrifos list

The simulator SHALL answer wsapoc `GetAll` with every synthetic apócrifo only with a valid `wsapoc`
ticket, answer `dummy` without one, and take failure injection under service `apoc`.

#### Scenario: Full list

- **WHEN** `GetAll` is called with a valid ticket
- **THEN** the answer lists every synthetic apócrifo with its CUIT and publication date

### Requirement: Simulated open-data portal serves registry datasets

The simulator SHALL answer CKAN `package_show` for the RNS and IGJ datasets with their
`metadata_modified` date and resources, and serve the RNS CSV and the IGJ ZIP (entities and
authorities CSVs) from the synthetic dataset, with failure injection under services `rns` and `igj`.

#### Scenario: Dataset metadata

- **WHEN** `package_show` is asked for the RNS dataset
- **THEN** the answer lists its CSV resource and its `metadata_modified` date

### Requirement: Simulated Central de Deudores

The simulator SHALL serve `Deudas/{id}` and `Deudas/ChequesRechazados/{id}` from synthetic debtors,
answer 404 for an identification without data and 400 for a malformed one, and take failure
injection under service `bcra`.

#### Scenario: Unknown debtor

- **WHEN** `Deudas/{id}` is asked for an identification without data
- **THEN** the answer is 404 with an error message

### Requirement: Simulated sanctions lists

The simulator SHALL serve the UN consolidated list as XML, the OFAC SDN list as `sdn.csv` and the
RePET listing as HTML, from synthetic entries, with failure injection under services `un`, `ofac`
and `repet`.

#### Scenario: RePET page

- **WHEN** the RePET listing is requested
- **THEN** the answer is an HTML table of designations with an "Actualizado al" date

### Requirement: Simulated screening vendor

The simulator SHALL serve a screening vendor search API that requires an API key and returns
synthetic PEP and adverse media candidates with similarity scores, with failure injection under
service `vendor`.

#### Scenario: Missing API key

- **WHEN** a search arrives without the API key
- **THEN** the simulator answers 401
