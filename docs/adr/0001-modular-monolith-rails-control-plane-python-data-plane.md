---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0001 Modular monolith: Rails control plane, Python data plane

## Context and problem

dossier is built by a small team (5 to 8 engineers). It needs a customer-facing API, case state,
rules and review screens, and also SOAP/REST/HTML source integrations, bulk data jobs and LLM
document extraction. The question is how many deployable codebases and services to run.

## Considered options

- One Rails monolith doing everything, connectors included.
- Microservices per concern (API, workflow, connectors, documents, decisions).
- Two codebases: Rails control plane plus one Python data plane (AI service, connector workers, data
  jobs sharing one SDK).

## Decision outcome

Chosen option: two codebases. Rails is the control plane (API, tenancy, case state, rules, review
console, queries) and the single writer of case state. Python is the data plane: the AI service,
connector workers and data jobs share one codebase and one connector SDK, and are stateless
executors. Scraping, SOAP/XML, bulk CSV and LLM tooling are stronger in Python, while Rails keeps
the product surface. Microservices would multiply deploys and debugging for a small team.

### Consequences

- Good: simple deploys and debugging; one owner of case state.
- Good: AI engineers own connectors and document extraction in one language.
- Bad: two languages and two test suites; boundaries must be enforced in code (module folders in
  Rails, import contracts in Python) instead of by the network.
- The only channels between the two are HTTP for document tasks and the `connector_tasks` table.

## Revisit when

- A module needs independent scaling or a separate compliance boundary (for example a LatAm PII
  cell, ADR 0010).

## Links

- [c4.md](../architecture/c4.md) §3 (containers) and §10
- [0002 Postgres as system of record](0002-postgres-as-system-of-record-and-read-model.md)
- [0005 Own-build durable workflow](0005-own-build-durable-workflow-on-postgres.md)
- [0010 US processing first](0010-us-processing-first-region-pinnable-pii.md)
