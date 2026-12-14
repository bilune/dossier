# applicant-authorization Specification

## Purpose

Whether the applicant may act for the company, whether they really control it, and the screening of the company and its people.

## Requirements

### Requirement: Applicant authorization

`applicant_authorization` SHALL `pass` when the applicant is a representative officer in force,
corroborated by IGJ when the company is registered there, or an attorney under a poder in force with
sufficient powers granted by a representative officer. It SHALL `fail` with `no_authority` without
any authority and SHALL be `unverified` without an applicant.

#### Scenario: Attorney with banking and administration powers

- **WHEN** the applicant is named in a poder in force with `administracion`, signed by a manager in office
- **THEN** `applicant_authorization` passes

### Requirement: Partial authority warns

`applicant_authorization` SHALL `warn` with `acta_company_mismatch`, `officer_not_in_registry`,
`mandate_expired`, `mandate_unverified`, `poder_expired`, `poder_validity_unknown`,
`poder_insufficient_powers` or `poder_grantor_unverified` when the applicant's authority is only
partly shown.

#### Scenario: Expired mandate

- **WHEN** the applicant is a manager whose mandate ended before the reference date
- **THEN** `applicant_authorization` warns with `mandate_expired`

### Requirement: Control proof needs two independent signals

`control_proof` SHALL count the officer match, an identity verification of the applicant and a bank
account held by the company, and SHALL `pass` with two or more, `warn` with one and be `unverified`
with none.

#### Scenario: One signal

- **WHEN** only the identity verification matched
- **THEN** `control_proof` warns with `control_proof_single_signal`

#### Scenario: Two signals

- **WHEN** the identity verification and the bank account titularity matched
- **THEN** `control_proof` passes

### Requirement: Screen the company and its people

`watchlists` SHALL screen the company name and every person of the case (applicant, officers, holders,
attorneys, beneficial owners) against sanctions lists, PEP and adverse media, and SHALL `warn` on any
hit, be `unverified` when a source did not answer and `pass` otherwise.

#### Scenario: PEP officer

- **WHEN** the PEP screening of one officer returns a match
- **THEN** `watchlists` warns with `pep_match`

### Requirement: A clean case can be approved

A case whose sources and documents are clean, with the applicant authorized, two control signals,
owners matching the declaration and no screening hit SHALL be `approved` when the policy enables
auto-approve and `needs_review` otherwise.

#### Scenario: Clean case

- **WHEN** the complete synthetic case runs with clean sources under a policy with auto-approve
- **THEN** the decision is `approved`
