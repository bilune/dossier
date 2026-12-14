## ADDED Requirements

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
