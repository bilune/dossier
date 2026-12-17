Issue: #9

# Proposal

## Why

Connector calls have no breaker, rate limit, bulkhead or retry policy, so one failing source is
called again on every task and a burst from one tenant can exhaust a source's quota.

## What Changes

- A resilience guard in the connector SDK wraps every connector call: deadline check, circuit
  breaker per connector, token buckets per connector and per tenant, a bulkhead per connector and
  full-jitter retries for retryable outcomes (c4.md §8, ADR 0008).
- Manifests gain `limits` (rate, per-tenant rate, concurrency, attempts, breaker threshold and open
  period) with conservative defaults.
- Guard state sits behind a `ResilienceState` interface with a Postgres implementation (tables
  `connector_breakers`, `rate_buckets`, `connector_health`; advisory locks for bulkhead slots, ADR
  0017 P-2) and an in-memory one for unit tests.
- The breaker half-opens through the connector's `probe()`; a health prober records every
  connector's probe in `connector_health` on a timer.
- The worker runs tasks through the guard and skips a connector whose breaker is open when the
  capability has another.
- The contract suite exercises every guard path against the simulator's failure injection.
- The simulator's failure injection can also last for a number of seconds or until cleared, so an
  outage that recovers can be staged.

Out of scope: re-check timers and dead letters (#21), routing modes other than first-available (#16).

## Capabilities

### Modified Capabilities

- `connector-runtime`: calls go through the resilience guard; health is probed and recorded.
- `source-simulator`: injected failures can be timed or open-ended.

## Impact

`python/src/dossier/connector_sdk`, `python/src/dossier/workers`, `python/src/dossier/sim`,
`apps/web/db/migrate`, `apps/web/db/structure.sql`.
