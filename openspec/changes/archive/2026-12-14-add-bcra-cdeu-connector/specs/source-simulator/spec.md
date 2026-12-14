## ADDED Requirements

### Requirement: Simulated Central de Deudores

The simulator SHALL serve `Deudas/{id}` and `Deudas/ChequesRechazados/{id}` from synthetic debtors,
answer 404 for an identification without data and 400 for a malformed one, and take failure
injection under service `bcra`.

#### Scenario: Unknown debtor

- **WHEN** `Deudas/{id}` is asked for an identification without data
- **THEN** the answer is 404 with an error message
