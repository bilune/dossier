## ADDED Requirements

### Requirement: Simulated wsapoc serves the apócrifos list

The simulator SHALL answer wsapoc `GetAll` with every synthetic apócrifo only with a valid `wsapoc`
ticket, answer `dummy` without one, and take failure injection under service `apoc`.

#### Scenario: Full list

- **WHEN** `GetAll` is called with a valid ticket
- **THEN** the answer lists every synthetic apócrifo with its CUIT and publication date
