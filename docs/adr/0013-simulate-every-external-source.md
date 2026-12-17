---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0013 Simulate every external source

## Context and problem

The connectors talk to ARCA (WSAA, constancia de inscripción, padrón A13, apócrifos), BCRA, open-data
portals, RePET and commercial vendors. ARCA needs an X.509 certificate tied to a CUIT, RENAPER needs a
convenio, vendors need contracts, and the open sources carry real personal data. The prototype must
still exercise the real adapters end to end, including outages.

## Considered options

- Mocks per test.
- Recordings of real responses (VCR).
- A source simulator service that serves one synthetic dataset over the real protocols, with failure
  injection, plus a live mode for open sources.
- The same simulator with no live mode at all.

## Decision outcome

Chosen option: a simulator service (`dossier.sim`, FastAPI) and no live mode. Connectors are written as
production adapters (request building, SOAP and REST parsing, error classification, deadlines) and only
their base URLs point at the simulator. The simulator serves the committed synthetic dataset and
exposes `/_control` endpoints to inject outages, latency, rate limits and malformed payloads per source.
Unit and contract tests run the simulator in process; the local stack runs it as a service.

### Consequences

- No real personal data or credentials anywhere, by construction.
- The outage and recovery flows (ADR 0008) can be demonstrated on demand.
- Fidelity depends on the simulator matching the published WSDLs and API manuals; drift against the
  real services is invisible until a live mode exists.

## Revisit when

- A real ARCA homologación certificate exists, or a demo needs real open data. Adding a live mode is a
  new ADR covering credentials, data handling and recording policy.

## Links

- [0004 Capability-based connector SDK](0004-capability-based-connector-sdk-and-versioned-country-packs.md)
- [0008 Source outage never blocks a case](0008-source-outage-never-blocks-a-case.md)
- [sources-ar.md](../architecture/sources-ar.md)
