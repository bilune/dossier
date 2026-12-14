---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0017 Prototype infrastructure substitutions

## Context and problem

The reference architecture (docs/architecture/) targets a managed PaaS, Azure Blob immutable storage,
Key Vault, a Redis-compatible store, a read replica, several LLM providers, a .docx report, packwerk
checks, an OCR fallback and Langfuse. A prototype run by one maintainer on a laptop needs the same
behaviour with less infrastructure.

## Considered options

- Build the full target stack.
- Substitute each component behind the same interface, with an explicit trigger to revert.

## Decision outcome

Chosen option: substitute, keeping the interfaces of the target.

| # | Target | Prototype | Revert when |
|---|---|---|---|
| P-1 | Azure Blob, immutable container | S3 API with Object Lock locally (RustFS; MinIO images are no longer published) | A demo of cloud immutability policies is needed |
| P-2 | Redis-compatible store for breakers, buckets, WSAA ticket lock | Postgres tables and advisory locks behind the same interface | Over ~50 connector calls/s or visible contention |
| P-3 | Postgres read replica | A `reading` role that points at the primary | Query API load tests show contention |
| P-4 | Key Vault | Environment variables from `.env` | A real ARCA certificate exists |
| P-5 | OpenAI, Anthropic, Groq, Azure OpenAI | Provider interface with fake and replay modes only (ADR 0014) | Live providers are added |
| P-6 | .docx report | Printable HTML report | An audience expects the .docx file |
| P-7 | packwerk | Folders and namespaces under `app/domain/` with documented entry points | A cross-module reach-in is found in review twice |
| P-8 | OCR fallback | Synthetic PDFs carry a text layer; scans go to the model path only | Scan-variant eval scores miss thresholds because of OCR |
| P-9 | Langfuse | GenAI spans in the local Tempo | Prompt iteration needs per-call inspection |

No hosting is created: the prototype runs locally only, so no deployment blueprint is kept.

### Consequences

- Every substitution sits behind the interface the target uses, so reverting one is an adapter change.
- Durability and isolation guarantees of the target (geo-redundancy, HSM-backed keys) are not tested.

## Revisit when

- Any trigger in the table fires, or the prototype needs to stay up for other people.

## Links

- [c4.md, deployment view](../architecture/c4.md)
- [0014 LLM provider interface](0014-llm-provider-interface-with-fake-and-replay-modes.md)
