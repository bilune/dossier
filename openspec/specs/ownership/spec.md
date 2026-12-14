# ownership Specification

## Purpose

How the ownership check derives beneficial owners from share registers and reconciles them with the declaration.

## Requirements

### Requirement: Derive beneficial owners from the share register

The `ownership` check SHALL derive each natural person's total share from the share register,
multiplying along corporate holders resolved through their known owner relationships and adding
across paths. Persons at or above the policy threshold SHALL be the beneficial owners; with none,
the officers in force SHALL be the senior managing officials. A cycle or a holder without identifier,
percentage or known owners SHALL leave the chain incomplete.

#### Scenario: Indirect owner

- **WHEN** a company holds 35% and its own register lists a person at 70%
- **THEN** that person is a beneficial owner at 24.5%

#### Scenario: Corporate holder with unknown owners

- **WHEN** a corporate holder has no owner relationships the tenant can see
- **THEN** `ownership` warns with `ownership_chain_incomplete`

### Requirement: Reconcile derived and declared owners

The check SHALL `warn` with `bo_declaration_mismatch` when the declared DNIs differ from the derived
beneficial owners, with `bo_declaration_missing` without a declaration, and with `register_missing`
without an extracted register; SHALL `fail` with `beneficial_owner_unidentified` when no natural
person is identified; and SHALL `pass` otherwise.

#### Scenario: 50/50 SRL declared as without owners

- **WHEN** the register shows two partners at 50% and the declaration lists none
- **THEN** `ownership` warns with `bo_declaration_mismatch`

#### Scenario: Declaration matches

- **WHEN** the declaration lists exactly the derived beneficial owners
- **THEN** `ownership` passes

### Requirement: Foreign corporate owners stop the chain

A corporate holder whose CUIT carries a foreign prefix SHALL stop the chain, and the check SHALL
`warn` with `foreign_owner`.

#### Scenario: Foreign holding

- **WHEN** the register lists a foreign company at 40%
- **THEN** `ownership` warns with `foreign_owner`
