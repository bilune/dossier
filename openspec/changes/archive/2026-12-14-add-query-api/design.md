# Design

## Addressing a node

Path identifiers are `<scheme>:<value>` (`ar.cuit:30799900013`, `ar.dni:90000001`, `ar.cuil:...`).
`EntityResolver.primary_key` turns them into the node key (a person's CUIT or CUIL names the person
keyed on their DNI), and the node is read without creating it. The node must be of the endpoint's
kind and visible to the tenant (`EntityProfile#visible?`: a visible fact or relationship); anything
else, a malformed identifier included, is a 404, so the API never tells whether another tenant knows
a node.

## Isolation

Every action already runs in `Dossier::TenantScope.within` as `dossier_api`, where row-level security
returns public rows and the tenant's own. The endpoints also filter with `visible_to(tenant_id)`, so
the same code is right outside the scope. Nodes are keys only and readable by the role; what is known
about them is in scoped tables. No projection tables: profiles and graphs are composed at read time
from `facts`, `identifiers` and `relationships` (ADR 0003's scope keys are those tables' scopes).

## Responses

- Profile (`/entities/{id}`, `/persons/{id}`): `id`, `type`, `identifiers`, and per field the current
  value, `conflict`, and each distinct value with its sources (`source`, `observed_at`, `fact_id`).
- Relationships (`/entities/{id}/relationships?kind=&depth=`): for each subject, field and source
  of the company's relationship facts, the edges of the latest listing (one document, or one
  connector task's answer), chosen among all the facts of that subject, field and source, so a newer
  register with unresolved holders still replaces the older one and an IGJ lookup about one person
  only replaces that person's earlier lookup. An appointment reported both as an officer and as a
  person's role is listed once; holdings are never merged (each register row is its own share). Owners that are
  companies are followed up to `depth` (1 to 8, default 1), multiplying shares into
  `indirect_percentage` along `path`; a cycle stops a path.
- Facts (`/entities/{id}/facts`): every visible fact about the node, plus the facts behind its
  relationships (an IGJ role lookup has the person as subject), with
  source, scope, confidence, times, snapshot digest and, for a document fact, the document's public
  ID, type and span.
- Changes (`/entities/{id}/changes?since=`): `since` is an RFC 3339 date-time with offset and every
  component in range, or a submission ID (its latest
  decision's time). For each field whose current value differs from the value known then (facts
  recorded until then), `before` and `after`.
- Roles (`/persons/{id}/roles`): the person's current relationships, with the company's identifier
  and legal name (or the name the IGJ role lists when nothing else names it).
- History (`/submissions/{id}/history`): read under the submission's share lock; status changes from
  the outbox, decisions with each check's
  outcome, and RFIs opened, answered or expired, in time order.

All are OpenAPI-validated in request specs.
