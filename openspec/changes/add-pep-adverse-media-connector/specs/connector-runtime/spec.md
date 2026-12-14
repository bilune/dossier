## ADDED Requirements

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
