Issue: #11

# Proposal

## Why

Raw source responses are only kept in the worker's memory, so a fact cannot be traced back to the
bytes it was read from.

## What Changes

- An `S3Sink` raw sink writes each snapshot to the evidence bucket under a content-addressed key
  (`snapshots/<connector>/<sha[:2]>/<sha256>`), with an S3 SHA-256 checksum, and never overwrites an
  existing key. The bucket's Object Lock default retention (COMPLIANCE) makes every object
  write-once (ADR 0017 P-1).
- The worker gives every guarded call an `S3Sink` for its connector.
- Snapshots carry `blob_key`; `contracts/schemas/connector_result.json` requires it.
- New table `source_snapshots` (one row per SHA-256), filled by the collector in the same
  transaction as the facts; `facts.snapshot_sha256` gains a foreign key to it.

Out of scope: tenant scoping of snapshot reads (no API reads them yet), retention beyond the local
bucket's default.

## Capabilities

### Modified Capabilities

- `connector-runtime`: snapshots are stored in the evidence bucket.
- `submission-run`: the collector indexes snapshots and facts reference them.

## Impact

`python/src/dossier/connector_sdk`, `python/src/dossier/workers`, `python/src/dossier/common/settings.py`,
`contracts/schemas/connector_result.json`, `contracts/examples`, `apps/web` (migration, collector,
`SourceSnapshot`).
