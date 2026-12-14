## ADDED Requirements

### Requirement: Task and result payloads follow their JSON Schemas

Connector task payloads SHALL follow `contracts/schemas/connector_task.json` and results
`contracts/schemas/connector_result.json`. The worker SHALL parse tasks and write results through the
Pydantic models generated from those schemas, `make contracts-check` SHALL fail when the models are
stale, and the shared examples in `contracts/examples/` SHALL be accepted or rejected alike by Ruby
and Python.

#### Scenario: Task breaks its contract

- **WHEN** a pending task's identifiers are not a list of `[scheme, value]` pairs
- **THEN** the worker completes it as `invalid_input` without calling a connector

#### Scenario: Result written by the worker

- **WHEN** the worker completes a task
- **THEN** its stored result validates against the result schema, including the facts' scope

#### Scenario: Stale generated models

- **WHEN** a schema changes without `make contracts`
- **THEN** `make contracts-check` fails
