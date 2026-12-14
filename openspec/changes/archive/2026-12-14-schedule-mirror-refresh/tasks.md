## 1. Refresh

- [x] 1.1 `refresh_due` with per-source intervals derived from each connector's maximum age
- [x] 1.2 Worker thread that runs it every five minutes on its own connection
- [x] 1.3 Integration tests: missing and stale loads refreshed, fresh load skipped, failure keeps the load and is retried

## 2. Verify

- [x] 2.1 Run `make check` and record the result
