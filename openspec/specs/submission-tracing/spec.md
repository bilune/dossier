# submission-tracing Specification

## Purpose

One trace per submission across the web app, workers and document pipeline, with source-health metrics and dashboards provisioned with the local stack.

## Requirements

### Requirement: One trace per submission

A submission's run SHALL start a trace that its document extraction, connector tasks, re-checks,
RFI answers and reviews join, across the web app, the connector worker and the document pipeline.

#### Scenario: Run with documents and connector tasks

- **WHEN** a submission runs, its documents are extracted and its connector results are collected
- **THEN** the run's span, the extraction spans, the pipeline's request spans, the worker's task
  spans and the collection spans share one trace ID

#### Scenario: Re-check after an outage

- **WHEN** a timer re-checks an unverified check
- **THEN** the re-check span belongs to the submission's trace

### Requirement: Source-health metrics

The connector worker SHALL report completed tasks and their duration per connector and outcome, the
breaker state of each connector and the number of pending tasks per capability.

#### Scenario: Tasks of two connectors

- **WHEN** the worker completes one task that a connector answers and one with no connector
- **THEN** the task counter and duration histogram report one point for each connector and outcome

#### Scenario: Open breaker and waiting tasks

- **WHEN** a connector's breaker is open and two of its tasks wait
- **THEN** the breaker gauge reads 2 for that connector and the queue gauge reads 2 for its capability

### Requirement: Provisioned dashboards

Starting the local stack SHALL load the Sources and Submissions dashboards into Grafana from the
repository.

#### Scenario: Fresh stack

- **WHEN** `make up` starts the stack
- **THEN** Grafana lists the dashboards tagged `dossier` without manual import
