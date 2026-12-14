## ADDED Requirements

### Requirement: Bulk sources are mirrored with an atomic swap

A mirror refresh SHALL store the downloaded file in the evidence store, load its records under a new
load and move the source's current-load pointer to it in one transaction. A refresh that fails at
any step SHALL record the load as failed and leave the current load and its records untouched.
Lookups SHALL read only the current load.

#### Scenario: Failed refresh

- **WHEN** a refresh fails after a previous one succeeded
- **THEN** lookups keep answering from the previous load and the failed load is recorded

#### Scenario: Successful refresh

- **WHEN** a refresh succeeds
- **THEN** lookups answer from the new load and its file is in the evidence store

### Requirement: Mirror refreshes refuse suspicious lists and never overlap

A refresh SHALL fail when the new list has no records or fewer than half the records of the current
load. Two refreshes of one source SHALL NOT run at the same time.

#### Scenario: Emptied list

- **WHEN** a download parses to no records while the current load has some
- **THEN** the refresh fails and lookups keep answering from the current load

### Requirement: Mirror lookups stay within the deadline and are not reused

Mirror lookups SHALL read within the task deadline, answering `unavailable` with
`deadline_exceeded` when it runs out, and SHALL NOT be answered from earlier task results.

#### Scenario: Expired deadline

- **WHEN** a mirror lookup starts after its deadline
- **THEN** it answers `unavailable` with `deadline_exceeded`

### Requirement: Mirror answers cite the list file

Facts from a mirror lookup SHALL reference the snapshot of the list file of the current load and
carry the load's source date in `country_ext.source_date`. A mirror without a current load, or whose
current load is older than its maximum age, SHALL answer `unavailable` without facts.

#### Scenario: Empty mirror

- **WHEN** a mirror has never loaded
- **THEN** its lookups are `unavailable` with `mirror_empty`

### Requirement: APOC lookups

The `ar_arca_apoc` connector SHALL answer `tax.apocryphal` for an `ar.cuit` or `ar.cuil`: a key on the
current list yields `tax.apocryphal` true and `tax.apocryphal_since` with its publication date; a key
absent from it yields `tax.apocryphal` false.

#### Scenario: Listed CUIT

- **WHEN** `tax.apocryphal` is asked for a CUIT on the list
- **THEN** the result is `ok` with `tax.apocryphal` true and its publication date
