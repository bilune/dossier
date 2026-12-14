## MODIFIED Requirements

### Requirement: Connector calls go through the resilience guard

The worker SHALL call connectors only through the resilience guard, which enforces the task
deadline, a circuit breaker per connector, token buckets per connector and per tenant, a bulkhead
per connector and full-jitter retries of `unavailable` and `rate_limited` outcomes up to the
manifest's `max_attempts`, never past the deadline. Guard state SHALL live behind the
`ResilienceState` interface, stored in Postgres in the local stack.

#### Scenario: Transient failure is retried

- **WHEN** the source fails once with HTTP 503 and then answers
- **THEN** the guard returns the source's answer after a second attempt

#### Scenario: Retry budget exhausted

- **WHEN** the source fails on every attempt
- **THEN** the guard returns `unavailable` after `max_attempts` calls, which leaves the check
  `unverified` with `source_unavailable`

#### Scenario: Deadline passed

- **WHEN** the task's deadline has passed
- **THEN** the guard returns `unavailable` with `deadline_exceeded` without calling the source

#### Scenario: Local rate limit

- **WHEN** the connector's or the tenant's token bucket stays empty until the task deadline
- **THEN** the guard returns `rate_limited` with `local_rate_limit` without calling the source

#### Scenario: Bulkhead full

- **WHEN** every concurrency slot of the connector is taken
- **THEN** the guard returns `unavailable` with `bulkhead_full` without calling the source

## ADDED Requirements

### Requirement: An empty token bucket delays the call

When a token bucket is empty, the guard SHALL wait for the next token, with jitter and outside the
bulkhead slot, and try again without spending one of the manifest's attempts. It SHALL return
`rate_limited` with `local_rate_limit` only when the wait would pass the task deadline.

#### Scenario: Burst within the deadline waits for tokens

- **WHEN** more calls arrive than the tenant's bucket holds and the deadline leaves time to refill
- **THEN** every call reaches the source and none returns `local_rate_limit`
