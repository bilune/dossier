# Tasks

## 1. Document facts

- [ ] 1.1 Migration: document reference and span on facts; `entities`, `persons`, `identifiers`, `relationships`, `resolution_proposals` with row-level security and grants
- [ ] 1.2 Pack mapping `document_facts.yaml`; `DocumentFacts.record!` in the extraction job

## 2. Resolution

- [ ] 2.1 `Legajo::Names`; node resolution on identifiers; relationships from officer, owner, attorney and role facts
- [ ] 2.2 Proposals for name-only parties
- [ ] 2.3 `EntityProfile` with per-source values and conflicts

## 3. Verification

- [ ] 3.1 Specs: document facts, three-source company, CUIL and DNI, relationships, proposals, conflicts, tenant visibility; `make check` passes
