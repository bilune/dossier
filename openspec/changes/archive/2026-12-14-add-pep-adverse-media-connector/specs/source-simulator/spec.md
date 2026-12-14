## ADDED Requirements

### Requirement: Simulated screening vendor

The simulator SHALL serve a screening vendor search API that requires an API key and returns
synthetic PEP and adverse media candidates with similarity scores, with failure injection under
service `vendor`.

#### Scenario: Missing API key

- **WHEN** a search arrives without the API key
- **THEN** the simulator answers 401
