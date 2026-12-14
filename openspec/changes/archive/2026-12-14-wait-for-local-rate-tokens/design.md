## Decision

`Guard.call` treats `local_rate_limit` from an attempt as a wait, not an attempt: it sleeps for the
refill interval of the slower bucket, `1 / min(rate_per_sec, tenant_rate_per_sec)`, scaled by a
jitter factor in [0.5, 1.5), and tries again. Before sleeping it checks that the wake-up time is
still before the request deadline; otherwise it returns the `rate_limited` result it has.

The attempt counter only advances on attempts that reached the admission step, so a burst that waits
for tokens keeps its full retry budget for real source failures.

## Alternatives

- Releasing the task back to the queue with a delay: also correct, but it needs a new task state and
  a second round trip through the database for a wait that lasts a fraction of a second.
- Raising the vendor connector's per-tenant rate: hides the burst for this case size only.
