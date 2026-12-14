---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0004 Capability-based connector SDK and versioned country packs

## Context and problem

Argentina is the first country; others (for example Peru) must follow without a full project each
time, and data vendors must be swappable. If checks call specific sources and country rules live in
platform code, every country and vendor change touches the core.

## Considered options

- Per-country code paths in the platform.
- A per-source connector base class called directly by checks.
- Checks request capabilities; connectors declare capabilities with manifests; country knowledge
  lives in versioned packs.

## Decision outcome

Chosen option: capabilities, manifests and packs. Checks name a capability (`entity.tax_status`),
never a vendor. Each connector declares a manifest: capabilities, input schemes, authority,
freshness, cost, limits, health probe and legal scope; the framework owns cache, breaker, retries,
deadlines, snapshots, fact writes and spans. A country pack is a versioned directory with
identifiers, entity types, document schemas and prompts, capability routing, rules, thresholds,
policies, RFI texts, report templates and eval sets, with a `shadow | beta | ga` lifecycle.

### Consequences

- Good: a new country is a pack plus connectors; a new vendor is a connector, a routing entry and a
  shadow period.
- Good: contract tests apply to every connector the same way.
- Bad: upfront abstraction work before the first country ships, paid back by the second.

## Revisit when

- Two consecutive countries still need platform changes: the abstraction is wrong and gets
  redesigned.

## Links

- [c4.md](../architecture/c4.md) §6 and §10
- [argentina.md](../architecture/argentina.md) §2.2
- [0001 Modular monolith](0001-modular-monolith-rails-control-plane-python-data-plane.md)
