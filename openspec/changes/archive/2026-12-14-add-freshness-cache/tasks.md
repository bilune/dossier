# Tasks

## 1. Contracts and schema

- [x] 1.1 `use` in the task schema and `connector_tasks`, `cached` in the result schema, examples, generated models
- [x] 1.2 Freshness windows per use in manifests

## 2. Cache

- [x] 2.1 Worker looks up the latest fresh result in scope before calling the connector
- [x] 2.2 Integration tests: public reuse across tenants, tenant isolation, stale results
