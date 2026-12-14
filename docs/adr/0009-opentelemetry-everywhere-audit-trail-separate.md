---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0009 OpenTelemetry everywhere; audit trail separate from telemetry

## Context and problem

A submission crosses Rails, Python workers, connectors and LLM calls; debugging needs one trace per
run. The data is full of PII (DNI, CUIT, names), which must never reach logs or traces. Separately,
the platform must prove what happened to a regulator, which sampled telemetry cannot do.

## Considered options

- Vendor-specific agents per language.
- OpenTelemetry SDKs in both languages, one collector with PII redaction, one backend for traces,
  metrics and logs.
- Using logs as the audit trail.

## Decision outcome

Chosen option: OpenTelemetry everywhere, audit trail kept apart. OTel SDKs in Rails and Python
propagate W3C `traceparent` over HTTP, job payloads and `connector_tasks.trace_context`. One
collector redacts identifier patterns and sensitive keys before export to a single backend (Grafana
Cloud or equivalent). Sentry stays for errors; Langfuse receives LLM spans with identifiers masked.
Audit evidence (snapshots, documents, LLM call records, facts, decisions, reviewer actions) lives in
Postgres append-only tables and an immutable blob container.

### Consequences

- Good: one trace per submission; switching backends is cheap behind OTLP.
- Bad: two kinds of retention and access control, kept apart on purpose.
- GenAI semantic conventions are still in development, so attribute names are pinned in one helper.

## Revisit when

- Backend vendor choice at renewal, by price.

## Links

- [c4.md](../architecture/c4.md) §7 and §10
- [0003 Facts with provenance](0003-facts-with-provenance-public-and-tenant-scope.md)
