---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0010 US processing first, region-pinnable PII

## Context and problem

Argentine PII is subject to Ley 25.326, which restricts transfers to countries without adequate
protection; the US is not on the adequacy list. The reference host has no LatAm region, and in
Azure Brazil South no current GPT model runs with in-region processing (only Global deployments)
while Claude cannot be deployed there.

## Considered options

- US processing under AAIP model clauses and zero-retention LLM terms.
- A full LatAm data plane from the start.
- US processing first, with every PII row and blob addressable by region so a LatAm cell is a
  deployment change.

## Decision outcome

Chosen option: US processing first, region-pinnable by design. Process in the US under model
clauses and zero-retention LLM terms; minimise what is sent to models (page routing, masking
identifiers not needed); tokenize identifiers in logs. Every PII-bearing row and blob carries a
`data_region` per tenant, and storage clients resolve the bucket or database by region, so a later
LatAm cell (Brazil South storage plus Python workers) needs no rewrite.

### Consequences

- Good: fast start; an honest answer to customers that frontier-LLM inference cannot be in-region in
  LatAm today with any major provider.
- Bad: a customer requiring residency needs a deployment step before onboarding.

## Revisit when

- A signed customer requires in-region storage (build the cell) or in-region inference (self-hosted
  open-weight extraction models in-region, evaluated against the golden set).

## Links

- [c4.md](../architecture/c4.md) §12 and §10
- [argentina.md](../architecture/argentina.md) §6
- [0001 Modular monolith](0001-modular-monolith-rails-control-plane-python-data-plane.md)
