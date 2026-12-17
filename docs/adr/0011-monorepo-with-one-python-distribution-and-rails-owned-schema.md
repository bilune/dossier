---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0011 Monorepo with one Python distribution and a Rails-owned schema

## Context and problem

ADR 0001 splits the system into a Rails control plane and a Python data plane. The repository layout
has to keep both codebases, the shared contracts and the country packs in step, while staying fast for
one maintainer working with coding agents.

## Considered options

- Polyrepo: one repository per codebase plus one for contracts.
- Monorepo with a uv workspace of five or more Python distributions (SDK, connectors, docpipe, sim, evals).
- Monorepo with one Rails app and one Python distribution split into subpackages.

## Decision outcome

Chosen option: monorepo with `apps/web` (Rails 8.1 on Ruby 4.0) and `python/` (one uv project, package
`dossier`). Contracts and country packs sit at the root because both sides read them. One Python lockfile
and one test run keep agent loops short; package boundaries are enforced by import-linter contracts
instead of packaging. Rails migrations are the only writer of the database schema, dumped to
`db/structure.sql` (not `schema.rb`) so row-level security policies and extensions survive; the
Python tests load the same file. Roles are cluster-wide and `pg_dump` leaves them out, so a separate
idempotent bootstrap script creates them before any schema load, in development, in tests and on a
fresh cluster.

Toolchain pins live in `mise.toml`: Ruby 4.0.10, Python 3.14, Node 22 (only for the OpenSpec and
markdownlint CLIs).

### Consequences

- A change that touches a contract, both codebases and a pack lands in one PR and one gate.
- Python subpackages can import each other unless an import-linter contract forbids it; the contracts
  are part of `make check`.
- `structure.sql` must be committed with every migration; the contracts check fails when it is stale.

## Revisit when

- A Python subpackage needs its own release cadence or deploy artifact.
- A second team owns one of the codebases.

## Links

- [0001 Modular monolith](0001-modular-monolith-rails-control-plane-python-data-plane.md)
- [0012 Contracts as JSON Schema and OpenAPI](0012-contracts-as-json-schema-and-openapi-with-generated-models.md)
