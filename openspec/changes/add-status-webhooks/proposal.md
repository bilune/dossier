Issue: #8

# Proposal

## Why

Clients have to poll to learn about status changes.

## What Changes

- A transactional outbox: creating a submission and every status change write an event row
  (`submission.created`, `submission.status_updated`) in the same transaction as the change.
- `POST /v1/webhook_endpoints` registers an HTTPS or HTTP endpoint and returns its signing secret
  once.
- A recurring job fans events out to the tenant's endpoints and delivers them with an HMAC-SHA256
  signature, an event ID for consumer dedupe and exponential backoff on failure.
- `POST /v1/events/{id}/replay` sends an event again, with the same event ID, to the tenant's
  current endpoints.
- ADR 0020: tenant-scoped requests hand work to jobs through rows, never by enqueuing Solid Queue
  jobs under the API role; this settles the Solid Queue grant item carried over to #6.

Out of scope: document events (documents do not exist yet), endpoint listing, rotation and deletion,
event type filters per endpoint, the opt-in `submission.checks_updated` event, encryption of signing
secrets at rest.

## Capabilities

### New Capabilities

- `status-webhooks`: outbox events, endpoint registration, signed delivery with retries, replay.

### Modified Capabilities

None.

## Impact

New tables and models in `apps/web`, a recurring job, `contracts/openapi/v1.yaml`, `db/grants.sql`,
ADR 0020.
