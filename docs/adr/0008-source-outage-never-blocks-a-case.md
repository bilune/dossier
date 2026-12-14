---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0008 Source outage never blocks a case

## Context and problem

ARCA and other government sources have outages, especially near tax filing deadlines. If a case
waits on a source, it can sit in `processing` indefinitely and one broken source slows every case.

## Considered options

- Block the case until the source answers.
- Fail the case when a source is down.
- Degrade: mark the check `unverified` with a reason, let the case continue, and re-check on a
  timer.

## Decision outcome

Chosen option: degrade. An outage produces an `unverified` check with `reason_code:
source_unavailable` and a re-check timer with exponential backoff up to 24 h. Breakers, bulkheads
and per-tenant token buckets isolate sources. Mirrors keep most checks alive. Synchronous endpoints
that need a source return 503 with `Retry-After`. The invariant checker guarantees every
non-terminal case has a pending task or a timer.

### Consequences

- Good: no hung cases; outages are visible in metrics as more `needs_review`.
- Bad: customers may receive a second `submission.status_updated` after a re-check.

## Revisit when

- Customers prefer to wait: make the wait a bounded policy parameter, never an unbounded block.

## Links

- [c4.md](../architecture/c4.md) §8, §11.1 and §10
- [argentina.md](../architecture/argentina.md) §3
- [0005 Own-build durable workflow](0005-own-build-durable-workflow-on-postgres.md)
