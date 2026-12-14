# Tasks

## 1. Guard

- [ ] 1.1 Manifest limits, `ResilienceState` interface and in-memory state
- [ ] 1.2 Guard: deadline, breaker with probe half-open, token buckets, bulkhead, full-jitter retries
- [ ] 1.3 Postgres state: migration for breakers, buckets and health; advisory-lock bulkhead

## 2. Worker and health

- [ ] 2.1 Worker runs tasks through the guard and skips connectors with an open breaker
- [ ] 2.2 Health prober recording `connector_health` on a timer

## 3. Simulator and contract suite

- [ ] 3.1 Timed and open-ended failure injection, `/_control/clear`
- [ ] 3.2 Contract suite guard checks run for every connector; Postgres state integration tests
