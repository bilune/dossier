---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0012 Contracts as JSON Schema and OpenAPI with generated models

## Context and problem

Rails and Python exchange connector tasks and document tasks through Postgres and HTTP (ADR 0001).
The public API, webhook payloads and the fact vocabulary are read by both sides and by customers.
Without one source of truth the two codebases drift silently.

## Considered options

- Hand-kept models on both sides.
- Protocol Buffers.
- JSON Schema 2020-12 for internal payloads and a hand-written OpenAPI document for the public API.

## Decision outcome

Chosen option: JSON Schema 2020-12 in `contracts/schemas/` and `contracts/openapi/v1.yaml`, written
first. Pydantic models are generated into `python/src/dossier/contracts/` by datamodel-code-generator
and committed; `make contracts-check` regenerates them and fails on any diff. Ruby validates payloads
at runtime with `json_schemer`, and request specs validate responses against OpenAPI with `committee`.
Shared examples in `contracts/examples/` (valid and invalid) are tested on both sides.

### Consequences

- Language-neutral contracts that agents can read without either codebase.
- Generated code is checked in, so a stale model is a failing gate rather than a runtime surprise.
- Schema changes need a regeneration step; `make contracts` does it.

## Revisit when

- Payload volume makes JSON parsing a measurable cost on the hot path.

## Links

- [0011 Monorepo layout](0011-monorepo-with-one-python-distribution-and-rails-owned-schema.md)
- [api-model.md](../architecture/api-model.md)
