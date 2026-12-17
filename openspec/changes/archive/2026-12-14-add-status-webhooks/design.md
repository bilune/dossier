# Design

## Outbox and delivery

`outbox_events` is the transactional record: `Submission` writes `submission.created` on create and
`submission.status_updated` from `transition_to!`, in the caller's transaction. The envelope
(`id`, `type`, `created_at`, `data`) is frozen at write time, so a replay sends the same content.

`WebhookDispatchJob` runs every second as the database owner. It fans unpublished events out into
`webhook_deliveries` (one per active endpoint) and sends due deliveries. A delivery is claimed by
moving `next_attempt_at` forward by a lease in a short transaction, so no transaction stays open
during the HTTP call and a crashed sender's delivery is retried when the lease ends.

## Signature

Each request carries `Dossier-Event-Id`, `Dossier-Timestamp` (Unix seconds) and
`Dossier-Signature: v1=<hex>`, where the hex is HMAC-SHA256 of `"<timestamp>.<body>"` with the
endpoint's secret. Consumers reject stale timestamps and dedupe on the event ID.

## Retries

A non-2xx answer, a timeout or a connection error schedules the next attempt after
`min(10 s * 2^(attempts - 1), 1 h)`; after 10 attempts the delivery is `failed`.

## Decisions

- [ADR 0020](../../../../docs/adr/0020-hand-work-from-tenant-scoped-requests-to-jobs-through-rows.md):
  no Solid Queue enqueue under the API role.
- Signing secrets are stored as plain text under row-level security and filtered from logs;
  encryption at rest belongs with the deployment's key management (ADR 0017).
