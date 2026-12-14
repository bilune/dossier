## ADDED Requirements

### Requirement: Shareholdings and powers

Extraction SHALL read the holders of a registro de accionistas and the grantor, attorneys, powers
and validity of a poder with grounded spans, SHALL report `shareholding_gap` when the holders'
percentages do not sum to 100% or their shares do not sum to the total issued, and SHALL report
`poder_expired` when a poder's validity ended before the reference date.

#### Scenario: Synthetic registers and powers

- **WHEN** each registro de accionistas and poder of the synthetic dataset is extracted
- **THEN** every non-null field has a span on its page and equals the label

#### Scenario: Holdings with a gap

- **WHEN** a register's holders account for 90% of the shares
- **THEN** the extraction reports finding `shareholding_gap`

#### Scenario: Expired poder

- **WHEN** a poder valid until 2025-10-31 is extracted with reference date 2026-12-01
- **THEN** the extraction reports finding `poder_expired`

#### Scenario: Indefinite poder

- **WHEN** a poder is granted for an indefinite term
- **THEN** `valid_until` is absent and no `poder_expired` finding is reported
