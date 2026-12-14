## ADDED Requirements

### Requirement: Simulated sanctions lists

The simulator SHALL serve the UN consolidated list as XML, the OFAC SDN list as `sdn.csv` and the
RePET listing as HTML, from synthetic entries, with failure injection under services `un`, `ofac`
and `repet`.

#### Scenario: RePET page

- **WHEN** the RePET listing is requested
- **THEN** the answer is an HTML table of designations with an "Actualizado al" date
