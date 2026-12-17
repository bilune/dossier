# dossier public API model

This is the reference API model for dossier. ADRs in `docs/adr/` and OpenSpec specs in `openspec/specs/` are authoritative where they differ from it, and the machine-readable contract is `contracts/openapi/v1.yaml`. The prototype substitutions are recorded in ADR 0017 (`docs/adr/0017-prototype-infrastructure-substitutions.md`).

The platform behind this API is described in [c4.md](c4.md); the Argentine specifics in [argentina.md](argentina.md); terms in the [glossary](../glossary.md).

## Principles

- **API first.** Everything the dashboard does goes through the same API.
- **Contract first.** The OpenAPI document is written before the code and request specs validate responses against it.
- **Additive only.** New check codes, document types, `reason_code` values, fields and webhook events are additive. Clients must ignore unknown check codes, fields and event types. Breaking changes would go to `/v2`, which is not planned.
- **Prefixed IDs.** Resources carry typed IDs (`sub_...`, `doc_...`, `evt_...`).

## Authentication and tenancy

- Server-to-server calls send the key in an `apiKey` header. Each key belongs to one tenant (account); every read and write is scoped to it.
- The upload widget uses a public key plus a per-submission token, so applicants never see the secret key.
- Countries are enabled per account (`country_code` must be enabled, e.g. `ar`).
- POST endpoints accept an `Idempotency-Key` header.

## Resources

| Endpoint | Purpose |
|---|---|
| `POST /v1/submissions` | Create a submission (`country_code`, `external_id`, `policy_id`, `business`, `applicant`). Validates identifiers synchronously (CUIT mod 11 and prefix vs entity type for `ar`); returns `422` on invalid input and `201` with status `pending` |
| `GET /v1/submissions/{id}` | Submission with status, `business` (owners, legal representatives) and links |
| `POST /v1/submissions/{id}/documents` | Upload a document with a `document_type`; instant validation runs synchronously (type, legibility, tax ID and name match) |
| `POST /v1/submissions/{id}/run` | Start verification; status moves to `processing` |
| `POST /v1/submissions/{id}/rfi_responses` | Answer a pending RFI with corrected `business` or `applicant` fields and document IDs uploaded through `/documents`; only valid in `pending_rfi`; affected checks are re-planned and the status returns to `processing` |
| `GET /v1/submissions/{id}/checks` | Check results for the submission |
| `PUT /v1/submissions/{id}/status` | The customer records its own final decision on a processed submission |
| `GET /v1/submissions/{id}/report` | Downloadable report of verified facts with sources |

The query surface (`entities`, `persons`, `relationships`, `changes`) is additive and described in [c4.md](c4.md) §5.3.

## Submission lifecycle

```text
pending → processing → needs_review | pending_rfi | approved | rejected
```

| Status | Meaning |
|---|---|
| `pending` | Created; documents can be added; not yet run |
| `processing` | Verification (and any platform-side review) in progress |
| `needs_review` | Automated checks finished; a human at the customer must decide |
| `pending_rfi` | Information is missing or inconsistent; the submission carries machine-readable RFI items |
| `approved` / `rejected` | Final outcome reached by policy (auto-approve is off by default) |

A re-check after a source outage may move a submission out of `needs_review` and emit `submission.status_updated` again; consumers must handle repeated status events.

## Checks and policies

- Each check returns one outcome: `pass`, `fail`, `warn` (a red flag that did not fail the check, e.g. "OFAC SDN, 72% name similarity") or `unverified` (the check could not be completed, e.g. a source was down).
- Optional fields on each check: `reason_code` (e.g. `source_unavailable`, `registry_not_online`) and `evidence[]` (snapshot or document references with page and span).
- Which checks run, their thresholds and whether auto-approve is enabled come from a policy, chosen per account or per submission with `policy_id` (e.g. `pol_ar_default`).
- Shared check codes: `business_existence`, `registry_existence`, `applicant_authorization`, `applicant_identity`, `ownership`, `watchlists`, plus document check codes. Country packs add their own (for `ar`: `arca_match`, `control_proof`, `credit_signal`, `apocryphal_invoicer`), which appear only on that country's submissions.

## Business object

- `business.owners[]`: owners with `ownership_percentage`, `shares`, `entity_type` (person or company, so ownership can be layered) and nationality.
- `business.legal_representatives[]`: people with `powers[]`. The `powers[].type` vocabulary follows the market's corporate law. For `ar`: `administracion`, `disposicion`, `bancario`, `judicial`, `general_amplio`, `especial` (with a scope string), plus `valid_until` and `granted_by`.
- Person identifiers per country live in country-specific fields (for `ar`: `dni`, `cuit_cuil`).
- Optional customer-supplied evidence: `identity_verification` (vendor, result, reference, timestamp) and `bank_account` (CBU/CVU and titularity result).

## Webhooks

Signed (HMAC) deliveries with an event ID for consumer dedupe, retried with backoff:

| Event | When |
|---|---|
| `submission.created` | A submission is created |
| `submission.status_updated` | Any status transition, including after a re-check |
| `document.created` | A document is uploaded |
| `document.validated` | Instant validation finished |
| `document.deleted` | A document is removed |

An opt-in `submission.checks_updated` event for re-checks after outages is additive.

## Errors and degraded sources

- `422` for invalid input with field-level errors; `401` for a missing or invalid key; `404` for resources outside the caller's tenant.
- Synchronous endpoints that depend on a source that is down return `503` with `Retry-After`. Asynchronous runs never fail because of a source: the affected check becomes `unverified` with `reason_code: source_unavailable` and a re-check is scheduled (ADR 0008).
