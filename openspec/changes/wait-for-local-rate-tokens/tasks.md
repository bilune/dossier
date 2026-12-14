## 1. Guard

- [ ] 1.1 Wait for the next token on `local_rate_limit` without spending an attempt, bounded by the deadline
- [ ] 1.2 Unit tests: a burst within the deadline reaches the source; an empty bucket until the deadline returns `local_rate_limit`; waiting keeps the retry budget

## 2. Verify

- [ ] 2.1 `make demo`: the happy path goes `processing -> approved`
- [ ] 2.2 Run `make check` and record the result
