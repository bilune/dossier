# Tasks

## 1. Local stack

- [ ] 1.1 Compose stack with Postgres, the evidence store, the collector and LGTM; `make up`, `down`, `psql`, `logs`
- [ ] 1.2 Roles bootstrap and collector masking rules

## 2. Rails control plane

- [ ] 2.1 Rails 8.1 app without generator boilerplate; RSpec, RuboCop, Brakeman, bundler-audit
- [ ] 2.2 Tenants, API keys and submissions with row-level security; grants applied outside structure.sql
- [ ] 2.3 API key authentication and tenant scope for `/v1`; `GET /v1/_ping` validated against the OpenAPI document
- [ ] 2.4 JSON logs with identifier masking, OpenTelemetry export when configured, Sentry only with a DSN

## 3. Verification

- [ ] 3.1 `make test-ruby` and `make lint-ruby` pass; `make check` passes
