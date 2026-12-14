Issue: #25

# Proposal

## Why

Facts, nodes and relationships are recorded with their scope, but clients cannot read them: there
is no way to ask what is known about a company or a person, who its officers and owners are, which
evidence backs a value, or what changed since a case was decided.

## What Changes

- `GET /v1/entities/{identifier}`: the company's profile (identifiers, and per field the current
  value, its sources and conflicts).
- `GET /v1/entities/{identifier}/relationships`: officers, owners and attorneys, with indirect
  ownership through corporate holders computed up to a depth.
- `GET /v1/entities/{identifier}/facts`: the evidence, every visible fact with its source, snapshot
  digest and document reference.
- `GET /v1/entities/{identifier}/changes?since=`: fields whose current value differs from the one
  known at a time or at a submission's latest decision.
- `GET /v1/persons/{identifier}` and `GET /v1/persons/{identifier}/roles`: a person's profile and
  the companies where they hold a role, a share or a power.
- `GET /v1/submissions/{id}/history`: the case's timeline of status changes, decisions, check
  attempts and RFIs.
- Every read runs under the API role with the tenant set, so row-level security limits it to public
  rows and the caller's own; a node the tenant cannot see is a 404.

## Capabilities

### New Capabilities

- `query-api`: read endpoints over facts, nodes, relationships and case history.

### Modified Capabilities

None.

## Impact

`apps/web` (routes, controllers, serializers, a graph walk), `contracts/openapi/v1.yaml`.
