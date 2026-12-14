---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0014 LLM provider interface with fake and replay modes

## Context and problem

ADR 0006 puts every LLM call behind a thin in-house gateway. Tests, evals and the local stack must be
deterministic and must not need API keys or spend money, and the prototype connects to no real service.

## Considered options

- Call provider SDKs directly and mock them in tests.
- Build the gateway with fake, replay, record and live modes from the start.
- Build the gateway with fake and replay modes only, and add live providers later.

## Decision outcome

Chosen option: an `LLMProvider` protocol with two implementations. `FakeProvider` returns fixtures keyed
by a hash of the request (document SHA-256, schema version, prompt version) and can inject failures and
latency to exercise fallback chains. `ReplayProvider` serves recorded cassettes keyed the same way plus
the model id. The gateway owns routing, budgets and GenAI span attributes, so adding a live provider is
an adapter, not a redesign. `.env.example` keeps placeholders for provider keys; nothing reads them yet.

### Consequences

- Evals and tests run offline and reproducibly in `make check`.
- Extraction quality numbers come from fixtures, not from real models, until live providers exist.

## Revisit when

- Live providers are added: a new ADR covering the provider list, key handling, budgets, zero-retention
  terms and how replay cassettes get recorded.

## Links

- [0006 No agent framework in the hot path](0006-no-agent-framework-in-the-hot-path.md)
- [c4.md, document and LLM pipeline](../architecture/c4.md)
