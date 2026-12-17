Issue: #7

# Proposal

## Why

A submission never leaves pending: nothing dispatches connector work or evaluates a check.

## What Changes

- `POST /v1/submissions/{id}/run` moves a pending submission to `processing`, creates a
  `business_existence` check run and dispatches an `entity.tax_status` connector task for its CUIT,
  inside the tenant scope (ADR 0020). Other statuses answer `409`.
- An owner-run recurring job collects completed tasks: it stores the result's facts with their
  snapshot reference and scope (ADR 0003), evaluates the check, and moves the submission to
  `needs_review`, or to `rejected` when the check fails, in one transaction.
- One trace per run: the request's span context travels in `connector_tasks.trace_context` to the
  Python worker and to the collector.
- `contracts/schemas/connector_task.json` and `connector_result.json` (ADR 0012) with generated
  Pydantic models in `python/src/dossier/contracts/`, `make contracts` and a `make contracts-check`
  gate in `make check-fast`, and shared valid and invalid examples tested on both sides. Rails
  validates task payloads before writing and results before trusting them; the worker parses tasks
  and writes results through the generated models. Settles the schema item carried over to #6.
- New tables `check_runs` and `facts`; `connector_tasks` gains `check_run_id` and `collected_at`.

Out of scope: the check planner and the explicit state machine with timers and re-checks (#21), the
rule pack and decision recorder (#22), auto-approve, snapshot storage in the evidence store (#11),
a checks endpoint.

## Capabilities

### New Capabilities

- `submission-run`: running a submission through its checks, collecting connector results into
  facts, evaluating checks and finishing the run.

### Modified Capabilities

- `connector-runtime`: task and result payloads follow the JSON Schemas in `contracts/schemas`.

## Impact

`apps/web` (migration, models, run endpoint, collector job), `python/src/dossier/workers`,
`python/src/dossier/contracts`, `contracts/schemas`, `contracts/examples`, `contracts/openapi/v1.yaml`,
`Makefile`.
