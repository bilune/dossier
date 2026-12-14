## ADDED Requirements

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
