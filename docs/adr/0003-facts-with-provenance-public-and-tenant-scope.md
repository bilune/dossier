---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0003 Facts with provenance as the canonical model; public and tenant scope

## Context and problem

The platform must answer queries ("all companies where DNI X is an officer", "what changed since
the last verification") and prove decisions to a regulator. Storing only check results loses where
each value came from. Data also arrives with different legal status: public source data any tenant
could fetch, and documents or vendor results bought under one customer's contract.

## Considered options

- Store check results and case snapshots per submission.
- Store append-only facts with provenance, and derive checks, decisions, reports and queries from
  them, with a scope per fact.
- Full event sourcing of every aggregate.

## Decision outcome

Chosen option: append-only facts with provenance and scope. Every assertion is a fact with a source,
an evidence pointer (snapshot or document span), `observed_at`, `valid_from`, `recorded_at` and a
scope: `public` (government and open data, shared across tenants) or `tenant:<id>` (customer
documents, declarations, vendor and identity results, visible only to that tenant). Queries return
public facts plus the caller's tenant facts, enforced in SQL and by row-level security.

### Consequences

- Good: "what changed" and "replay this decision" become cheap set operations.
- Good: a second customer onboarding the same company sees public facts immediately but never
  another tenant's extraction.
- Bad: storage grows; facts are small and blobs are tiered, so this is acceptable.
- Tests must query as another tenant to prove isolation.

## Revisit when

- A legal opinion allows a cross-tenant graph built on some tenant data.

## Links

- [c4.md](../architecture/c4.md) §5.1, §5.2 and §10
- [0002 Postgres as system of record](0002-postgres-as-system-of-record-and-read-model.md)
- [0009 OpenTelemetry everywhere; audit trail separate](0009-opentelemetry-everywhere-audit-trail-separate.md)
