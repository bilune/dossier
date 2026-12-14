# connector-runtime Specification

## Purpose

How connectors report source answers as classified outcomes and provenanced facts, and how workers run them.

## Requirements

### Requirement: Connectors classify every outcome

A connector SHALL return exactly one outcome per request: `ok`, `not_found`, `unavailable`,
`rate_limited`, `invalid_input` or `parse_error`. Only `ok` carries facts, and error details SHALL NOT
contain the requested identifier.

#### Scenario: Unreachable or failing source

- **WHEN** the source answers with HTTP 503 or a SOAP fault
- **THEN** the connector returns `unavailable` without facts

#### Scenario: Unreadable answer

- **WHEN** the source answers with a body that is not valid XML
- **THEN** the connector returns `parse_error` without facts

#### Scenario: Invalid identifier

- **WHEN** the request carries a CUIT with a wrong check digit
- **THEN** the connector returns `invalid_input` without calling the source

### Requirement: Facts carry their snapshot

Every fact SHALL reference the SHA-256 of a raw snapshot the connector stored through the raw sink.

#### Scenario: Contract suite checks provenance

- **WHEN** the contract suite runs a connector's golden records
- **THEN** every returned fact's `snapshot_sha256` is present in the sink

### Requirement: ARCA tickets are reused

The ARCA connector SHALL obtain a WSAA ticket with a CMS-signed login ticket request and reuse it until
five minutes before it expires.

#### Scenario: Second lookup reuses the ticket

- **WHEN** two lookups run within the ticket's lifetime
- **THEN** WSAA is called once

### Requirement: Workers claim tasks exclusively

The connector worker SHALL claim one pending task with `FOR UPDATE SKIP LOCKED`, run it and store its
outcome and result in the same transaction.

#### Scenario: Task completes

- **WHEN** a pending `system.echo` task exists
- **THEN** the worker marks it `done` with outcome `ok`, one attempt and the echoed fact

#### Scenario: Nothing pending

- **WHEN** no task is pending
- **THEN** the worker reports that it found no work

### Requirement: Task and result payloads follow their JSON Schemas

Connector task payloads SHALL follow `contracts/schemas/connector_task.json` and results
`contracts/schemas/connector_result.json`. The worker SHALL parse tasks and write results through the
Pydantic models generated from those schemas, `make contracts-check` SHALL fail when the models are
stale, and the shared examples in `contracts/examples/` SHALL be accepted or rejected alike by Ruby
and Python.

#### Scenario: Task breaks its contract

- **WHEN** a pending task's identifiers are not a list of `[scheme, value]` pairs
- **THEN** the worker completes it as `invalid_input` without calling a connector

#### Scenario: Result written by the worker

- **WHEN** the worker completes a task
- **THEN** its stored result validates against the result schema, including the facts' scope

#### Scenario: Stale generated models

- **WHEN** a schema changes without `make contracts`
- **THEN** `make contracts-check` fails

### Requirement: Connector calls go through the resilience guard

The worker SHALL call connectors only through the resilience guard, which enforces the task
deadline, a circuit breaker per connector, token buckets per connector and per tenant, a bulkhead
per connector and full-jitter retries of `unavailable` and `rate_limited` outcomes up to the
manifest's `max_attempts`, never past the deadline. Guard state SHALL live behind the
`ResilienceState` interface, stored in Postgres in the local stack.

#### Scenario: Transient failure is retried

- **WHEN** the source fails once with HTTP 503 and then answers
- **THEN** the guard returns the source's answer after a second attempt

#### Scenario: Retry budget exhausted

- **WHEN** the source fails on every attempt
- **THEN** the guard returns `unavailable` after `max_attempts` calls, which leaves the check
  `unverified` with `source_unavailable`

#### Scenario: Deadline passed

- **WHEN** the task's deadline has passed
- **THEN** the guard returns `unavailable` with `deadline_exceeded` without calling the source

#### Scenario: Local rate limit

- **WHEN** the connector's or the tenant's token bucket stays empty until the task deadline
- **THEN** the guard returns `rate_limited` with `local_rate_limit` without calling the source

#### Scenario: Bulkhead full

- **WHEN** every concurrency slot of the connector is taken
- **THEN** the guard returns `unavailable` with `bulkhead_full` without calling the source

### Requirement: Circuit breaker opens on failures and half-opens through the probe

The breaker SHALL open after `breaker_failures` consecutive `unavailable` answers from the source
and short-circuit calls to `unavailable` with `breaker_open` for `breaker_open_for`. After that the
first caller SHALL run the connector's `probe()`: a healthy probe allows one trial call, which
closes the breaker on success; an unhealthy probe or a failed trial re-opens it. Local denials SHALL
NOT count as failures.

#### Scenario: Breaker opens

- **WHEN** the source fails `breaker_failures` times in a row
- **THEN** the next call returns `unavailable` with `breaker_open` without calling the source

#### Scenario: Probe closes the breaker

- **WHEN** the open period is over and the probe is healthy
- **THEN** a trial call is made and its success closes the breaker

#### Scenario: Unhealthy probe keeps it open

- **WHEN** the open period is over and the probe fails
- **THEN** the call returns `unavailable` with `breaker_open` and the breaker opens again

#### Scenario: Open breaker falls through to another connector

- **WHEN** a capability has two connectors and the first one's breaker is open
- **THEN** the worker runs the task on the second one

### Requirement: Connector health is probed and recorded

A health prober SHALL run every registered connector's `probe()` on a timer and record health,
latency and detail per connector in `connector_health`.

#### Scenario: Probe recorded

- **WHEN** the prober runs while the constancia service is injected as unavailable
- **THEN** `connector_health` shows `ar_arca_ci` unhealthy with the probe's detail

### Requirement: The contract suite covers the guard

The contract suite SHALL run each connector through every guard path (retry, exhausted budget,
breaker open, half-open probe healthy and unhealthy, deadline) against the simulator's failure
injection.

#### Scenario: Connector test runs the guard paths

- **WHEN** a connector's tests run the contract suite's guard checks
- **THEN** every path returns the outcome the guard specifies

### Requirement: Fresh results are reused within their scope

Before calling a connector, the worker SHALL look for the latest `ok` result of the same connector,
capability and identifiers. A public result SHALL be reusable by every tenant; a tenant result only
by the tenant that owns it. When every snapshot of that result was fetched within the manifest's
freshness window for the task's `use`, the worker SHALL complete the task with that result marked
`cached` and SHALL NOT call the source. A use without a window SHALL never be served from cache.

#### Scenario: Public result reused across tenants

- **WHEN** tenant A's task got a public `ok` result a minute ago and tenant B asks the same
  connector the same question
- **THEN** B's task completes with A's facts marked `cached` and the source is not called

#### Scenario: Tenant result stays with its tenant

- **WHEN** tenant A's task got a tenant-scoped `ok` result and tenant B asks the same question
- **THEN** B's task calls the source

#### Scenario: Stale result

- **WHEN** the latest result's snapshot is older than the use's window
- **THEN** the worker calls the source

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

### Requirement: Padrón A13 resolves DNIs and identities

The `ar_arca_a13` connector SHALL answer `person.tax_ids` for an `ar.dni` with one `person.tax_id`
fact per key A13 returns, and `person.identity` for an `ar.cuil` or `ar.cuit` with name, DNI, birth
date, key status and deceased facts. A13's "no existe persona" fault SHALL be `not_found` with the
fault stored as its snapshot. Identifiers that do not fit the capability SHALL be `invalid_input`
without a call.

#### Scenario: DNI to CUIL

- **WHEN** `person.tax_ids` is asked for DNI 90000002
- **THEN** the result is `ok` with `person.tax_id` 27900000028

#### Scenario: Unknown DNI

- **WHEN** `person.tax_ids` is asked for a DNI A13 does not know
- **THEN** the result is `not_found` with a stored snapshot and no facts

#### Scenario: Deceased person

- **WHEN** `person.identity` is asked for a deceased person's CUIL
- **THEN** the facts carry `person.deceased` true and `person.deceased_on`

### Requirement: Capabilities are catalogued

`contracts/capabilities.json` SHALL list every capability a registered connector declares, with the
schemes its first identifier may use, optional extra schemes, the fact fields an `ok` result may
carry and its routing, and SHALL validate against `contracts/schemas/capability_catalog.json`.

#### Scenario: Connector and catalog drift

- **WHEN** a connector declares a capability or golden fact field missing from the catalog
- **THEN** the unit tests fail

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

### Requirement: RNS registration lookups

The `ar_rns` connector SHALL answer `entity.registration` for an `ar.cuit` on the current RNS load with
the company's legal name, type, incorporation date, registration number and fiscal and legal
addresses, the fiscal address status included, each fact carrying the dataset date as its source
date. A CUIT absent from the load SHALL be `not_found` with the list file as its snapshot.

#### Scenario: Registered company

- **WHEN** `entity.registration` is asked for a CUIT in the RNS dataset
- **THEN** the result is `ok` with its legal name and the dataset's `metadata_modified` date as source date

#### Scenario: Unknown company

- **WHEN** `entity.registration` is asked for a CUIT missing from the dataset
- **THEN** the result is `not_found` with the list file as its snapshot

### Requirement: IGJ authority lookups in both directions

The `ar_igj` connector SHALL answer `entity.officers` for an `ar.cuit` with one `entity.officer` fact
per authority (name, role, document type and number), and `person.roles` for an `ar.dni` with one
`person.role` fact per company where that document holds a role (company CUIT and name, and its
roles there).
Keys absent from the current load SHALL be `not_found`.

#### Scenario: Reverse person search

- **WHEN** `person.roles` is asked for a DNI that is an authority in two companies
- **THEN** the result is `ok` with two `person.role` facts

### Requirement: BCRA situations map to a canonical credit status

The `ar_bcra_cdeu` connector SHALL answer `credit.debts` for an `ar.cuit` or `ar.cuil` from the latest
reported period with `credit.status` set from the worst situation across lenders (1 `normal`, 2
`special_watch`, 3 `substandard`, 4 `high_insolvency_risk`, 5 `irrecoverable`, 6
`irrecoverable_technical`), the raw situation in `country_ext.ar.situacion`, plus the total debt in
pesos, the maximum days late and one `credit.lender` fact per lender. A 404 SHALL be `ok` with
`credit.reported` false.

#### Scenario: Worst situation wins

- **WHEN** a debtor has lenders in situations 1 and 2
- **THEN** `credit.status` is `special_watch` with `ar.situacion` 2

#### Scenario: Not in the Central de Deudores

- **WHEN** the API answers 404 for the identification
- **THEN** the result is `ok` with `credit.reported` false and the 404 body as its snapshot

### Requirement: Rejected checks are reported

The connector SHALL answer `credit.rejected_checks` with the number of rejected checks, how many are
unpaid, and one `credit.rejected_check` fact per check with cause, lender, date, amount and payment
date. A 404 SHALL be `ok` with a zero count.

#### Scenario: Unpaid rejected checks

- **WHEN** a debtor has three unpaid checks rejected for lack of funds
- **THEN** the counts are 3 and 3 and each check carries its cause

### Requirement: Sanctions lists screen names with fuzzy Spanish matching

The `un_sc_list`, `us_ofac_sdn` and `ar_repet` connectors SHALL answer `screening.sanctions` for a
`person.name` or `entity.name` from their current mirror load, with a `screening.sanctions_hits`
count and one `screening.sanctions_hit` per entry whose name or alias scores at least 0.85,
carrying the score. Matching SHALL ignore accents, case, punctuation and particles, treat Spanish
spelling variants as equal and tolerate a missing middle name.

#### Scenario: Near match

- **WHEN** a person is screened under a spelling that differs from a listed name in accents and one
  given name
- **THEN** the list answers a hit with its similarity score

#### Scenario: Unrelated name

- **WHEN** a name shares only a common surname with a listed entry
- **THEN** the list answers zero hits

### Requirement: Routing all requires every connector

For a capability catalogued with routing `all`, the worker SHALL call every registered connector of
the capability and complete the task `ok` with their merged facts and snapshots only when every one
answers `ok`; otherwise the task SHALL be `unavailable` with `list_unavailable`.

#### Scenario: One list unavailable

- **WHEN** one sanctions list mirror is empty or stale while the others answer
- **THEN** the screening task is `unavailable` and carries no facts

### Requirement: PEP and adverse media vendor screening

The `vnd_screening` connector SHALL answer `screening.pep` and `screening.adverse_media` for a
`person.name`, optionally refined by `ar.dni` or `person.birth_year`, keeping vendor candidates that
score at least 0.85 and whose DNI and birth year do not contradict the query, as tenant-scoped facts
with the score and the PEP category or article.

#### Scenario: Seeded PEP

- **WHEN** a seeded PEP is screened by name and DNI
- **THEN** the result holds a `screening.pep_match` with its category and score

#### Scenario: Near miss under the threshold

- **WHEN** a name the vendor scores below 0.85 is screened
- **THEN** the result holds zero hits

#### Scenario: Vendor outage

- **WHEN** the vendor is unavailable
- **THEN** the result is `unavailable`, which leaves the screening check unverified

### Requirement: An empty token bucket delays the call

When a token bucket is empty, the guard SHALL wait for the next token, with jitter and outside the
bulkhead slot, and try again without spending one of the manifest's attempts. It SHALL return
`rate_limited` with `local_rate_limit` only when the wait would pass the task deadline.

#### Scenario: Burst within the deadline waits for tokens

- **WHEN** more calls arrive than the tenant's bucket holds and the deadline leaves time to refill
- **THEN** every call reaches the source and none returns `local_rate_limit`

### Requirement: Mirrors are refreshed on a schedule

The worker SHALL refresh each bulk mirror whose current load is missing or older than its refresh
interval, a quarter of the connector's maximum age, checking every five minutes. A failed refresh
SHALL keep the previous load and be retried on the next check, and a refresh held by another process
SHALL be skipped.

#### Scenario: Stale mirror refreshed

- **WHEN** a mirror's current load is older than its refresh interval
- **THEN** the next check loads a new copy and makes it current

#### Scenario: Fresh mirror left alone

- **WHEN** a mirror's current load is newer than its refresh interval
- **THEN** the check does not download the list

#### Scenario: Failed refresh retried

- **WHEN** a refresh fails
- **THEN** the previous load stays current and the next check tries again
