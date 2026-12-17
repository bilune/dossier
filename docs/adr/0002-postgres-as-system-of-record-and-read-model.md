---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0002 Postgres as system of record and read model

## Context and problem

dossier stores cases, append-only facts, an ownership/officer graph, projections for queries, name
search, a job queue and source mirrors. Each could have a specialised store (graph DB, search
cluster, event bus), at the cost of more systems to secure, sync and back up.

## Considered options

- Postgres only, with projections and a read replica.
- Postgres plus a graph database (Neo4j, Neptune) for ownership and officer queries.
- Postgres plus a search cluster (OpenSearch/Elastic) for name search.
- CQRS with an event bus (Kafka) and a separate read store.

## Decision outcome

Chosen option: Postgres only. Ownership chains are shallow (typically fewer than 5 levels) and
queries are anchored on one entity or one person, which recursive CTEs answer in milliseconds with
the right indexes. `pg_trgm` and `unaccent` cover name search for millions of rows. Projection
tables updated by jobs after commit ("CQRS-lite") plus a read replica handle heavy reads without a
second source of truth.

### Consequences

- Good: one store to secure, audit and back up; no sync lag.
- Good: projections are rebuildable from facts with one command.
- Bad: some analyst and graph queries are slower than on specialised stores; they are measured.
- Materialized views are avoided on hot paths.

## Revisit when

- Whole-graph analytics (shared directors across thousands of companies, fraud rings) becomes a
  product feature, or p95 of graph endpoints exceeds 1 s after indexing.
- Multi-country fuzzy search with phonetic ranking across more than 50M rows, or adverse-media full
  text search.

## Links

- [c4.md](../architecture/c4.md) §5.4 (read model decision) and §10
- [0001 Modular monolith](0001-modular-monolith-rails-control-plane-python-data-plane.md)
- [0003 Facts with provenance](0003-facts-with-provenance-public-and-tenant-scope.md)
