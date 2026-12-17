---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0020 Hand work from tenant-scoped requests to jobs through rows

## Context and problem

API requests run as `dossier_api` under row-level security (tenant scope). Some of them must start
background work: deliver a webhook, dispatch a connector task. Enqueuing a Solid Queue job from inside
the scope would need `dossier_api` to read and write Solid Queue's tables, which hold every tenant's
jobs and arguments and have no tenant column for a policy.

## Considered options

- Grant `dossier_api` the Solid Queue privileges it needs and enqueue inside the scope.
- Enqueue after the tenant transaction commits, as the owner (`after_commit`).
- Write a tenant-owned row (outbox event, connector task) inside the scope and let owner-run
  recurring jobs or the Python workers pick it up.

## Decision outcome

Chosen option: tenant-owned rows. The request writes the row in its own transaction, so the work
commits or rolls back with the change that caused it (the outbox property ADR 0005 relies on), and
`dossier_api` keeps no access to Solid Queue tables. Owner-run jobs (`WebhookDispatchJob`, the
result collector) poll those rows with `FOR UPDATE SKIP LOCKED`. Jobs running as the owner may still
enqueue Solid Queue jobs directly.

### Consequences

- Good: no cross-tenant table is reachable from the API role; a crash between commit and enqueue
  cannot lose work.
- Bad: pick-up latency is the polling interval (one second) instead of immediate.
- A spec pins that `dossier_api` has no privilege on any Solid Queue table.

## Revisit when

- Polling latency or load becomes measurable on the primary database.
- Solid Queue gains tenant-aware row-level security.

## Links

- [0005 Own-build durable workflow](0005-own-build-durable-workflow-on-postgres.md)
- [0015 Solid Queue in the main database](0015-solid-queue-in-the-main-database.md)
