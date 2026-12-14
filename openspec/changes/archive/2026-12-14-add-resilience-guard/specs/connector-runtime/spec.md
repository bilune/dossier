## ADDED Requirements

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

- **WHEN** the connector's or the tenant's token bucket is empty on every attempt
- **THEN** the guard returns `rate_limited` without calling the source

#### Scenario: Bulkhead full

- **WHEN** every concurrency slot of the connector is taken
- **THEN** the guard returns `unavailable` with `bulkhead_full` without calling the source

### Requirement: Circuit breaker opens on failures and half-opens through the probe

The breaker SHALL open after `breaker_failures` consecutive `unavailable` answers from the source
and short-circuit calls to `unavailable` with `breaker_open` for `breaker_open_for`. After that the
first caller SHALL run the connector's `probe()`: a healthy probe allows one trial call, which
closes the breaker on success; an unhealthy probe or a failed trial re-opens it. Local denials SHALL
NOT count as failures.

#### Scenario: Breaker opens

- **WHEN** the source fails `breaker_failures` times in a row
- **THEN** the next call returns `unavailable` with `breaker_open` without calling the source

#### Scenario: Probe closes the breaker

- **WHEN** the open period is over and the probe is healthy
- **THEN** a trial call is made and its success closes the breaker

#### Scenario: Unhealthy probe keeps it open

- **WHEN** the open period is over and the probe fails
- **THEN** the call returns `unavailable` with `breaker_open` and the breaker opens again

#### Scenario: Open breaker falls through to another connector

- **WHEN** a capability has two connectors and the first one's breaker is open
- **THEN** the worker runs the task on the second one

### Requirement: Connector health is probed and recorded

A health prober SHALL run every registered connector's `probe()` on a timer and record health,
latency and detail per connector in `connector_health`.

#### Scenario: Probe recorded

- **WHEN** the prober runs while the constancia service is injected as unavailable
- **THEN** `connector_health` shows `ar_arca_ci` unhealthy with the probe's detail

### Requirement: The contract suite covers the guard

The contract suite SHALL run each connector through every guard path (retry, exhausted budget,
breaker open, half-open probe healthy and unhealthy, deadline) against the simulator's failure
injection.

#### Scenario: Connector test runs the guard paths

- **WHEN** a connector's tests run the contract suite's guard checks
- **THEN** every path returns the outcome the guard specifies
