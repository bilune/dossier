# connector-runtime Specification

## Purpose

How connectors report source answers as classified outcomes and provenanced facts, and how workers run them.

## Requirements

### Requirement: Connectors classify every outcome

A connector SHALL return exactly one outcome per request: `ok`, `not_found`, `unavailable`,
`rate_limited`, `invalid_input` or `parse_error`. Only `ok` carries facts, and error details SHALL NOT
contain the requested identifier.

#### Scenario: Unreachable or failing source

- **WHEN** the source answers with HTTP 503 or a SOAP fault
- **THEN** the connector returns `unavailable` without facts

#### Scenario: Unreadable answer

- **WHEN** the source answers with a body that is not valid XML
- **THEN** the connector returns `parse_error` without facts

#### Scenario: Invalid identifier

- **WHEN** the request carries a CUIT with a wrong check digit
- **THEN** the connector returns `invalid_input` without calling the source

### Requirement: Facts carry their snapshot

Every fact SHALL reference the SHA-256 of a raw snapshot the connector stored through the raw sink.

#### Scenario: Contract suite checks provenance

- **WHEN** the contract suite runs a connector's golden records
- **THEN** every returned fact's `snapshot_sha256` is present in the sink

### Requirement: ARCA tickets are reused

The ARCA connector SHALL obtain a WSAA ticket with a CMS-signed login ticket request and reuse it until
five minutes before it expires.

#### Scenario: Second lookup reuses the ticket

- **WHEN** two lookups run within the ticket's lifetime
- **THEN** WSAA is called once

### Requirement: Workers claim tasks exclusively

The connector worker SHALL claim one pending task with `FOR UPDATE SKIP LOCKED`, run it and store its
outcome and result in the same transaction.

#### Scenario: Task completes

- **WHEN** a pending `system.echo` task exists
- **THEN** the worker marks it `done` with outcome `ok`, one attempt and the echoed fact

#### Scenario: Nothing pending

- **WHEN** no task is pending
- **THEN** the worker reports that it found no work
