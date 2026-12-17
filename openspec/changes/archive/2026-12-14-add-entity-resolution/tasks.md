# Tasks

## 1. Document facts

- [x] 1.1 Migration: document reference and span on facts; `entities`, `persons`, `identifiers`, `relationships`, `resolution_proposals` with row-level security and grants
- [x] 1.2 Pack mapping `document_facts.yaml`; `DocumentFacts.record!` in the extraction job

## 2. Resolution

- [x] 2.1 `Dossier::Names`; node resolution on identifiers; relationships from officer, owner, attorney and role facts
- [x] 2.2 Proposals for name-only parties
- [x] 2.3 `EntityProfile` with per-source values and conflicts

## 3. Verification

- [x] 3.1 Specs: document facts, three-source company, CUIL and DNI, relationships, proposals, conflicts, tenant visibility; `make check` passes
