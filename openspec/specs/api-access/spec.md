# api-access Specification

## Purpose

How API clients authenticate and how every API request is confined to the data of the caller's tenant.

## Requirements

### Requirement: API key authentication

The API SHALL authenticate every `/v1` request by the `apiKey` header. Keys SHALL be stored only as
SHA-256 digests, and a revoked key SHALL be rejected like an unknown one.

#### Scenario: Valid key

- **WHEN** a client calls `GET /v1/_ping` with an active key
- **THEN** the API answers `200` with `{"status": "ok", "tenant_id": <the key's tenant>}`

#### Scenario: Missing or unknown key

- **WHEN** a client calls a `/v1` endpoint without a key or with an unknown key
- **THEN** the API answers `401` with an error body `{"error": {"code": "unauthorized", "message": ...}}`

#### Scenario: Revoked key

- **WHEN** a client calls a `/v1` endpoint with a key whose `revoked_at` is set
- **THEN** the API answers `401`

### Requirement: Tenant isolation in the database

Each authenticated request SHALL run in a transaction as the `dossier_api` role with `app.tenant_id`
set to the caller's tenant, and row-level security on tenant-owned tables SHALL limit reads and
writes to that tenant. A request that has not set a tenant SHALL see no tenant-owned rows.

#### Scenario: Reading another tenant's rows

- **WHEN** code running in tenant A's scope queries `submissions`
- **THEN** only tenant A's submissions are returned

#### Scenario: Writing a row for another tenant

- **WHEN** code running in tenant A's scope inserts a submission for tenant B
- **THEN** the database rejects the insert

### Requirement: Liveness endpoint

The application SHALL answer `GET /up` with `200` when it boots, without authentication.

#### Scenario: Health check

- **WHEN** a load balancer calls `GET /up`
- **THEN** the application answers `200`

### Requirement: Responses match the published contract

Every `/v1` response SHALL validate against `contracts/openapi/v1.yaml`; request specs SHALL assert it.

#### Scenario: Ping response shape

- **WHEN** the ping request spec runs
- **THEN** both the `200` and the `401` bodies validate against the OpenAPI document
