---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0005 Own-build durable workflow on Postgres; Temporal as escape hatch

## Context and problem

Each submission fans out to about ten capabilities and a document pipeline, waits for results,
decides, and may wait hours for a re-check or days for an RFI answer or a human. Failure looks like
a case stuck in `processing`, a duplicate webhook or a lost re-check.

## Considered options

- Own build: explicit state machine in Rails on a Postgres-backed job queue, durable timers as rows,
  `SKIP LOCKED` task table for Python workers.
- Temporal (Cloud or self-host): strongest semantics, new programming model.
- Restate: per-invocation journal, single binary, young Ruby SDK.
- Inngest, DBOS: no Ruby SDK.
- Hatchet: Ruby SDK pre-1.0.
- AWS Step Functions: cross-cloud, high lock-in.
- Render Workflows: days old at evaluation time, Ruby only via HTTP.

## Decision outcome

Chosen option: own build on Postgres. The workflow is shallow (plan, fan out, collect, decide, wait
for a timer or an RFI) with no compensations, so it is a state machine rather than a program that
needs replay. The state must live in Postgres anyway for the API, query API and console; an engine
would hold a second copy. One database is simpler to operate and audit, and Rails engineers can own
it immediately. An invariant checker (no non-terminal case without a pending task or timer),
idempotent tasks and a transactional outbox cover the classic failure modes.

### Consequences

- Good: no new vendor, subprocessor or programming model.
- Bad: we own about 1-2k lines of workflow code and its bugs; the invariant checker and property
  tests on the state machine are mandatory.

## Revisit when

Move to Temporal Cloud (or Restate if self-hosting is required) when any of these happens:

- Workflows stop being shallow (multi-step monitoring lifecycles, recursive cross-border ownership
  investigations, compensations across systems).
- More than about 2 production incidents per quarter come from the home-grown orchestration despite
  the invariant checker.
- Orchestration code passes about 3k lines or two engineers spend most of their time on it.
- Engineering grows past about 12 people with several teams writing workflows.

## Links

- [c4.md](../architecture/c4.md) §9 and §10
- [0008 Source outage never blocks a case](0008-source-outage-never-blocks-a-case.md)
- [0001 Modular monolith](0001-modular-monolith-rails-control-plane-python-data-plane.md)
