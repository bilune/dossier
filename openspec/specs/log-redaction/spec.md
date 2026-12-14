# log-redaction Specification

## Purpose

Keeps taxpayer and national identity numbers out of logs, traces and error reports.

## Requirements

### Requirement: Structured logs without identifiers

The web application SHALL write logs as one JSON object per line with `time`, `level` and `message`,
plus `trace_id` and `span_id` when a span is active, and SHALL mask CUIT, CUIL and DNI numbers in the
message before writing it.

#### Scenario: Identifier in a log message

- **WHEN** the application logs `lookup 30-71234567-1`
- **THEN** the written line is JSON whose message reads `lookup ****`

#### Scenario: Identifier after a percent-encoded colon

- **WHEN** the application logs a request to `/v1/persons/ar.dni%3A90000001`
- **THEN** the number is masked as when the colon is plain

#### Scenario: Short numbers are kept

- **WHEN** the application logs `retry 3 of 250`
- **THEN** the message is written unchanged

### Requirement: Collector-side masking

The OpenTelemetry collector SHALL mask the same identifier patterns in span attributes and log bodies
before exporting them, as a second line of defence.

#### Scenario: Identifier in a span attribute

- **WHEN** a span reaches the collector with an attribute containing `20281234561`
- **THEN** the exported attribute contains `****` instead

### Requirement: Spans redacted before export

The web application and the Python services SHALL mask CUIT, CUIL and DNI numbers in span names,
attributes and events, and SHALL drop URL query strings, unmatched request paths and exception
messages, before spans leave the process.

#### Scenario: A query names a person

- **WHEN** a request to `/v1/persons/ar.dni:90000001/roles?name=JUAN+CARLOS+PEREYRA` is traced
- **THEN** no exported span contains the DNI or the name

#### Scenario: A case runs

- **WHEN** a submission runs and its documents are extracted
- **THEN** no exported span contains the company's CUIT or its officers' DNIs or names

#### Scenario: An error quotes its input

- **WHEN** a request fails with an exception whose message contains a name
- **THEN** the exported span records the exception type without the message
