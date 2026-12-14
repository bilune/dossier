Issue: #4

# Proposal

## Why

There is no running application or local infrastructure, so no behaviour can be built or verified.

## What Changes

- A local stack in `compose.yaml`: Postgres 18 with the API role, an S3-compatible evidence store with
  Object Lock, an OpenTelemetry collector that masks identifiers, Grafana LGTM.
- The Rails 8.1 control plane in `apps/web`: API key authentication, tenant isolation through
  row-level security, `GET /up`, `GET /v1/_ping`, JSON logs with identifier masking, OpenTelemetry
  traces, Solid Queue in the primary database, Mission Control at `/jobs`.
- `contracts/openapi/v1.yaml` with the ping operation, enforced by request specs.

Out of scope: submissions endpoints, connectors, the Python data plane, deployment.

## Capabilities

### New Capabilities

- `api-access`: API key authentication, tenant isolation in the database, liveness, contract conformance.
- `log-redaction`: identifier masking in application logs and in the collector.

### Modified Capabilities

None.

## Impact

New `apps/web`, `compose.yaml`, `infra/`, `contracts/openapi/v1.yaml`, Makefile targets `up`, `down`,
`psql`, `logs`, `test-ruby`, `lint-ruby`.
