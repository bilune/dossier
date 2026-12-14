## ADDED Requirements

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
