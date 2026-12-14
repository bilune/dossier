## ADDED Requirements

### Requirement: Simulated padrón A13 serves synthetic people

The simulator SHALL answer A13's `getIdPersonaListByDocumento` and `getPersona` only with a valid
`ws_sr_padron_a13` ticket, from the synthetic people dataset, answer `dummy` without a ticket, and
answer an unknown DNI or key with a "No existe persona" SOAP fault. Its failures are injected under
service `a13`.

#### Scenario: Unknown key

- **WHEN** `getPersona` asks for a valid CUIL that is not in the dataset
- **THEN** the answer is a SOAP fault "No existe persona con ese Id"
