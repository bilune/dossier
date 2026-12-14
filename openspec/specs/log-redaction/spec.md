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
