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
