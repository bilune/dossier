# Tasks

## 1. Contracts

- [x] 1.1 JSON Schemas for connector tasks and results, shared examples, generated models, `make contracts` and `make contracts-check`
- [x] 1.2 Worker parses tasks and writes results through the generated models, with the result scope

## 2. Run

- [x] 2.1 `check_runs` and `facts` tables, task links, row-level security and grants
- [x] 2.2 Run endpoint dispatching the `entity.tax_status` task inside the tenant scope, with its OpenAPI operation
- [x] 2.3 Collector job: facts with snapshot references, `business_existence` evaluation, final status
- [x] 2.4 Trace context from the run through the task to the collector

## 3. Verification

- [x] 3.1 Request, job and isolation specs; Python tests for the worker trace and result contract; end-to-end run against the simulator; `make check` passes
