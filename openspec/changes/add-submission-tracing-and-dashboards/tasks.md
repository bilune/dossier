# Tasks

## 1. Trace

- [ ] 1.1 Store the run's trace context on the submission
- [ ] 1.2 Join extraction, re-checks, RFI answers and reviews to it; send `traceparent` to the pipeline
- [ ] 1.3 Pipeline joins the caller's trace; LLM calls are spans

## 2. Metrics and dashboards

- [ ] 2.1 Worker task counter and duration; breaker and queue gauges
- [ ] 2.2 Sources and Submissions dashboards provisioned from `infra/grafana`

## 3. Redaction

- [ ] 3.1 Redacting span exporter in the web app, instrumentation on in specs

## 4. Verification

- [ ] 4.1 Specs for one trace and no identifiers in spans; Python tests for pipeline trace and metrics
- [ ] 4.2 Live run against the stack shows one trace across web, worker and docpipe
