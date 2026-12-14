## ADDED Requirements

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
