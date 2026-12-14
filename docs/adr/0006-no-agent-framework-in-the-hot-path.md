---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0006 No agent framework in the hot path; typed LLM steps behind a thin gateway

## Context and problem

Document classification and extraction use LLMs from several providers. Failure looks like wrong or
ungrounded facts, runaway cost or a provider outage. Agent frameworks offer flexibility and
durability, but add behaviour that is hard to evaluate and bound.

## Considered options

- An agent framework (LangGraph or similar) running each document as an agent.
- Direct provider SDKs called from each step.
- Typed Python functions per step behind an in-house gateway, using Pydantic AI as a library for
  typed outputs and provider fallback.
- A hosted gateway or proxy (LiteLLM, Portkey, OpenRouter, Cloudflare AI Gateway).

## Decision outcome

Chosen option: typed steps behind a thin gateway. Each LLM step takes an input and returns a
Pydantic schema with span pointers, validated by deterministic code and idempotent by
`(document_sha256, schema_version, prompt_version, model)`. Durability comes from the orchestrator
(ADR 0005): a step is a task that can be retried. The gateway adds routing config, fallback chains,
per-tenant budgets, redaction, evidence records and GenAI spans.

### Consequences

- Good: predictable cost and behaviour; easy to evaluate in CI.
- Good: provider swaps are configuration plus an eval run.
- Bad: agentic flexibility is deferred.

## Revisit when

- Bounded investigative agents are needed (for example researching a foreign corporate
  shareholder): adopt LangGraph or Pydantic AI with a durable backend, with a tool allowlist, step
  budget, typed output and human sign-off.

## Links

- [c4.md](../architecture/c4.md) §4.3, §9.2 and §10
- [0005 Own-build durable workflow](0005-own-build-durable-workflow-on-postgres.md)
- [0007 Deterministic decision engine](0007-deterministic-decision-engine-llms-never-approve.md)
