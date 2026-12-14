# Tasks

## 1. Evidence sink

- [x] 1.1 `S3Sink` with content-addressed keys, SHA-256 checksum and no overwrite; `blob_key` on snapshots and in the result schema
- [x] 1.2 Worker stores snapshots through the evidence sink

## 2. Index

- [x] 2.1 `source_snapshots` table, collector writes rows, foreign key from facts

## 3. Verification

- [x] 3.1 Integration tests against the local bucket (digest, single version, retention) and collector specs
