## ADDED Requirements

### Requirement: Facts reference an indexed snapshot

The collector SHALL record each snapshot of a trusted result in `source_snapshots` (one row per
SHA-256, with connector, version, operation, content type, `blob_key` and fetch time) in the same
transaction as the facts, and every fact's `snapshot_sha256` SHALL reference such a row.

#### Scenario: Snapshot indexed once

- **WHEN** two tasks return the same snapshot
- **THEN** `source_snapshots` holds one row for it and both tasks' facts reference it
