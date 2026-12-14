## ADDED Requirements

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
