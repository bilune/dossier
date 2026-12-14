# Design

## Guard order

For each attempt, up to `limits.max_attempts`:

1. Deadline passed: `unavailable` (`deadline_exceeded`), no call.
2. Breaker open and its open period not over: `unavailable` (`breaker_open`), no call and no retry.
   Open period over: the first caller moves it to half-open and runs `probe()`; a healthy probe lets
   that caller make a trial call, an unhealthy one re-opens it. Other callers short-circuit while it
   is half-open.
3. Token from the connector bucket and the tenant bucket, else `rate_limited`
   (`local_rate_limit`).
4. A bulkhead slot, else `unavailable` (`bulkhead_full`).
5. The call. `unavailable` from the connector counts as a breaker failure (it covers timeouts, 5xx
   and SOAP faults); `ok` and `not_found` close the breaker; other outcomes leave it alone.

Retryable outcomes (`unavailable`, `rate_limited`) are retried after a full-jitter delay,
`uniform(0, min(2 s, 0.2 s * 2^(attempt-1)))`, unless the delay would cross the deadline. Local
denials (steps 3 and 4) never count as breaker failures.

## Breaker policy

The breaker opens after `breaker_failures` consecutive failures (default 5) for `breaker_open_for`
(default 30 s). c4.md §8 also names an error-rate rule (50 % over 20 calls); consecutive failures
are enough for one worker pool and keep state to one row, so the rate rule waits until traffic
shows it is needed.

## State in Postgres

- `connector_breakers`: one row per connector (`state`, `consecutive_failures`, `opened_at`).
  Transitions are single statements, so concurrent workers never lose a failure or both win the
  half-open transition.
- `rate_buckets`: one row per bucket key (`tokens`, `refilled_at`); a take refills and decrements
  in one conditional upsert.
- Bulkhead slots: session advisory locks `(hashtext('bulkhead:' || connector), slot)` on the
  state's own connection, so a crashed worker releases its slots with its session.
- `connector_health`: last probe per connector.

The state uses its own autocommit connection: the worker's claim transaction stays open during the
call, and breaker rows must not be locked for that long.

The guard takes the clock, sleep and random source as parameters so tests run without waiting.
