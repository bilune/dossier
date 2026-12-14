## ADDED Requirements

### Requirement: Snapshots are stored write-once in the evidence bucket

The worker SHALL store every raw answer a connector reads facts or a not-found from through a raw sink that writes it to the evidence
bucket under a key derived from its SHA-256, with an S3 SHA-256 checksum, and SHALL NOT overwrite an
existing key. Each snapshot SHALL carry its `blob_key`. The bucket SHALL apply Object Lock retention
to every object.

#### Scenario: Snapshot stored under its digest

- **WHEN** a connector stores a response through the evidence sink
- **THEN** the object under the snapshot's `blob_key` hashes to the snapshot's `sha256`

#### Scenario: Same bytes stored twice

- **WHEN** two lookups store byte-identical responses
- **THEN** the bucket holds one object version under that key

#### Scenario: Evidence under retention

- **WHEN** someone deletes a stored snapshot's object version
- **THEN** the bucket refuses
