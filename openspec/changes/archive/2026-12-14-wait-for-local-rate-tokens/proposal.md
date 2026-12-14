Issue: #67

## Why

A complete case dispatches about nine screening tasks at once, more than the vendor connector's
per-tenant bucket allows in one second. The guard answers the overflow `rate_limited`
(`local_rate_limit`), `watchlists` turns unverified and the case detours through `needs_review`
until the re-check approves it. Our own bucket being empty says nothing about the source, so it
should delay the call, not fail the check.

## What changes

- When a token bucket is empty, the guard waits for the next token, with jitter, and tries again
  without spending one of the manifest's attempts.
- It returns `rate_limited` with `local_rate_limit` only when waiting would pass the task deadline.
- The wait happens outside the bulkhead slot, so a waiting call does not hold concurrency.

## Out of scope

- Rate limits announced by the source (HTTP 429), which stay retryable `rate_limited` outcomes.
- Changing any connector's configured rates.
