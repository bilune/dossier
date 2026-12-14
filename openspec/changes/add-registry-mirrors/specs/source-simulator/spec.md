## ADDED Requirements

### Requirement: Simulated open-data portal serves registry datasets

The simulator SHALL answer CKAN `package_show` for the RNS and IGJ datasets with their
`metadata_modified` date and resources, and serve the RNS CSV and the IGJ ZIP (entities and
authorities CSVs) from the synthetic dataset, with failure injection under services `rns` and `igj`.

#### Scenario: Dataset metadata

- **WHEN** `package_show` is asked for the RNS dataset
- **THEN** the answer lists its CSV resource and its `metadata_modified` date
