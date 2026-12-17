# status-webhooks Specification

## Purpose

How clients learn about submission changes without polling: outbox events, signed webhook delivery with retries, and replay.

## Requirements

### Requirement: Status changes and their events commit together

Creating a submission SHALL write a `submission.created` outbox event, and every status change SHALL
write a `submission.status_updated` event carrying the new and the previous status, in the same
transaction as the change. Each event SHALL have an ID of the form `evt_` followed by 32 hexadecimal
characters.

#### Scenario: Status change commits

- **WHEN** a submission moves from `pending` to `processing`
- **THEN** the status and one `submission.status_updated` event are stored together

#### Scenario: Status change rolls back

- **WHEN** the transaction that changes a status rolls back
- **THEN** neither the status change nor its event is stored

### Requirement: Register webhook endpoints

`POST /v1/webhook_endpoints` SHALL register an absolute `http` or `https` URL for the caller's
tenant and answer `201` with the endpoint ID (`whe_...`) and a signing secret, which is returned
only in this response and its idempotent replay. Other URLs SHALL answer `422` with a field error on
`url`.

#### Scenario: Valid URL

- **WHEN** a client posts `{"url": "https://hooks.example.test/dossier"}`
- **THEN** the API answers `201` with the endpoint ID, the URL and a secret starting with `whsec_`

#### Scenario: Invalid URL

- **WHEN** a client posts a URL without an `http` or `https` scheme
- **THEN** the API answers `422` with a field error on `url`

### Requirement: Webhook destinations stay local

Because every integration runs locally, an endpoint's host SHALL be `localhost`, a loopback address,
a name under the reserved `.test` domain or a host listed in `DOSSIER_WEBHOOK_ALLOWED_HOSTS`, compared
case-insensitively. Deliveries SHALL re-check the host and SHALL NOT use a proxy from the environment.

#### Scenario: Non-local host

- **WHEN** a client posts `{"url": "https://hooks.example.com/dossier"}`
- **THEN** the API answers `422` with a field error on `url`

#### Scenario: Local host in another spelling

- **WHEN** a client posts `{"url": "http://LOCALHOST:8080/hooks"}`
- **THEN** the API answers `201`

### Requirement: Signed webhook delivery

Each event SHALL be delivered to every active endpoint of its tenant as a JSON `POST` with the
headers `Dossier-Event-Id`, `Dossier-Timestamp` and `Dossier-Signature` (`v1=` followed by the hex
HMAC-SHA256 of `<timestamp>.<body>` keyed with the endpoint's secret). Events SHALL never be sent to
another tenant's endpoints.

#### Scenario: Delivery succeeds

- **WHEN** the dispatcher runs and the endpoint answers `2xx`
- **THEN** the endpoint received the event with a valid signature and the delivery is `delivered`

#### Scenario: Tenant isolation

- **WHEN** tenant A's submission changes status
- **THEN** no delivery is created for tenant B's endpoints

### Requirement: Retries with backoff

A delivery that fails (non-2xx answer, timeout or connection error) SHALL be retried after
`min(10 s * 2^(attempts - 1), 1 h)`, and SHALL be marked `failed` after 10 attempts. A delivery being
sent SHALL NOT be sent concurrently by another dispatcher run.

#### Scenario: Endpoint fails, then recovers

- **WHEN** the endpoint answers `500` on the first attempt and `200` later
- **THEN** the second attempt waits at least 10 seconds and the delivery ends `delivered`

#### Scenario: Endpoint keeps failing

- **WHEN** the endpoint fails 10 times
- **THEN** the delivery is `failed` and is not attempted again

### Requirement: Replay an event

`POST /v1/events/{id}/replay` SHALL schedule a new delivery of the event, with the same event ID and
body, to each of the tenant's active endpoints, and answer `202` with the event. Events of other
tenants SHALL answer `404`.

#### Scenario: Replay

- **WHEN** a client replays an event it already received
- **THEN** its endpoints receive the same event ID and body again

#### Scenario: Another tenant's event

- **WHEN** a client replays an event of another tenant
- **THEN** the API answers `404`
