---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0007 Deterministic decision engine; LLMs never approve

## Context and problem

A KYB decision must be explainable to a regulator and replayable. LLMs are good at reading
documents and writing summaries, but their outputs are not bit-exact and cannot carry approval
authority in a regulated process.

## Considered options

- An LLM judges the case and proposes approve or reject.
- Deterministic, versioned rule packs over grounded facts, with LLMs limited to extraction and
  explanation.
- An external rules engine.

## Decision outcome

Chosen option: deterministic rule packs evaluated in Ruby, with no external rules engine. Outcomes
come from versioned rules over facts. Auto-approve requires authoritative or grounded evidence on
every critical check and an explicit policy flag, and is off by default per customer until measured
precision on audited samples reaches at least 99%. Auto-reject happens only on hard facts. LLMs
write the reviewer summary and RFI wording from verified facts only.

### Consequences

- Good: explainable decisions; decision replay is exact: the same facts, per-input outcomes (value,
  not found or unavailable, with reason), rule pack, policy version and evaluation time give the
  same outcome. Freshness windows are measured from the recorded
  evaluation time, never from the replay time.
- Bad: some cases an LLM could "judge" go to human review instead.

## Revisit when

- Never for approve or reject authority. Thresholds are tuned with data.

## Links

- [c4.md](../architecture/c4.md) §4.4 and §10
- [argentina.md](../architecture/argentina.md) §2.8
- [0006 No agent framework in the hot path](0006-no-agent-framework-in-the-hot-path.md)
