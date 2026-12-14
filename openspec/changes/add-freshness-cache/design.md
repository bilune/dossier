# Design

## Where the cache lives

The cache reads `connector_tasks`, not `facts`. A completed task already holds the whole classified
result (facts and the snapshots they point at), keyed by the connector that produced it, its
capability and its identifiers, which is the cache key the issue names. Reading facts instead would
need to rebuild a result from rows written by another process and lose the snapshot set.

Freshness is the oldest `fetched_at` among the result's snapshots, so a result served from cache
keeps the age of the source answer it copies, and a chain of cache hits never extends it.

## Scope

Public results (ADR 0003) are reusable by any tenant, since any tenant could fetch them. Tenant
results are reusable only by the tenant that owns the task. The scope is the result's own, so a
connector whose manifest changes scope never serves an older result into the wrong scope.

## Facts from a cached result

The collector records the facts of a cached result again, with the original `observed_at` and a new
`recorded_at`. Facts are append-only assertions; re-asserting one at a new decision point is what
the decision recorder (#22) needs, and avoids a second code path in the collector. The `cached` flag
in the stored result tells the two apart.
