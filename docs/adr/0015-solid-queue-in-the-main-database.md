---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0015 Solid Queue in the main database

## Context and problem

ADR 0005 builds the per-submission workflow on a Postgres-backed job queue. Rails needs a queue for
jobs, recurring tasks (timers, invariant checker) and webhook delivery.

## Considered options

- GoodJob.
- Solid Queue in a separate database (the Rails 8 default).
- Solid Queue in the primary database.
- Sidekiq with Redis.

## Decision outcome

Chosen option: Solid Queue in the primary database. Enqueuing a job commits in the same transaction as
the state change that caused it, which is the outbox property ADR 0005 relies on, and there is one
database to run. Recurring tasks cover timers. Mission Control Jobs is mounted at `/jobs` behind HTTP
basic auth.

### Consequences

- Queue tables share the primary database's load and backups.
- No Redis anywhere in the stack (see ADR 0017).

## Revisit when

- Queue polling shows up as a measurable share of primary database load.

## Links

- [0005 Own-build durable workflow](0005-own-build-durable-workflow-on-postgres.md)
