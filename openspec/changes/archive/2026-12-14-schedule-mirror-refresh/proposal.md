Issue: #69

## Why

Bulk mirrors are refreshed only by `make mirrors`. A mirror older than its connector's maximum age
answers `mirror_stale`, so its checks stay unverified and cases drift to review.

## What changes

- The worker checks the mirrors every five minutes and refreshes each one whose current load is
  missing or older than its refresh interval, a quarter of the connector's maximum age.
- A failed refresh is logged, keeps the previous load and is retried on the next check; a refresh
  already running elsewhere is skipped.
- `make mirrors` keeps refreshing on demand.

## Out of scope

- Changing any connector's maximum age or the refresh safety checks.
