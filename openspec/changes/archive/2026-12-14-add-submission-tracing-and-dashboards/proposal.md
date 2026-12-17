Issue: #36

# Proposal

## Why

A submission crosses the web app, its jobs, the connector workers and the document pipeline, and
nothing ties those steps together: each job starts its own trace, and there are no metrics or
dashboards for source health.

## What Changes

- A submission keeps the trace context of its run; document extraction, connector work, re-checks,
  RFI answers and reviews join that trace, and the document pipeline joins it from `traceparent`.
  LLM calls are spans of the pipeline's request.
- The connector worker reports tasks per connector and outcome, task duration, breaker state and
  queue depth per capability; the document pipeline reports request duration per route.
- Two Grafana dashboards, Sources and Submissions, are provisioned from `infra/grafana` when the
  local stack starts.
- The web app redacts spans before export: identifiers are masked in names, attributes and events,
  and query strings are dropped.

## Capabilities

### New Capabilities

- `submission-tracing`: one trace per submission, source-health metrics and provisioned dashboards.

### Modified Capabilities

- `log-redaction`: spans are redacted in the process before they reach the collector.

## Impact

`apps/web` (migration, tracing, extraction job, review, initializer), `python/src/dossier` (telemetry,
docpipe, worker, LLM tracing), `infra/grafana`, `compose.yaml`.
