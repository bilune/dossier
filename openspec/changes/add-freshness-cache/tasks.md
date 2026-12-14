# Tasks

## 1. Contracts and schema

- [ ] 1.1 `use` in the task schema and `connector_tasks`, `cached` in the result schema, examples, generated models
- [ ] 1.2 Freshness windows per use in manifests

## 2. Cache

- [ ] 2.1 Worker looks up the latest fresh result in scope before calling the connector
- [ ] 2.2 Integration tests: public reuse across tenants, tenant isolation, stale results
