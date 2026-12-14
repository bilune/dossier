# Tasks

## 1. Derived checks

- [x] 1.1 Pack checks with `documents` and `derivation`; planner creates them pending; run starts them once their documents settle
- [x] 1.2 Evaluator captures signals; rule pack matches signals; RFI items with a document type
- [x] 1.3 RFI answers re-plan derived checks and add missing document checks; stuck detection covers pending checks

## 2. Ownership

- [x] 2.1 Migration and contract: `declared_beneficial_owners` on submissions
- [x] 2.2 `Derivations::Ownership`: graph, threshold, foreign owners, cycles, senior managing officials, reconciliation
- [x] 2.3 `ownership` in checks, rules, policy and RFI messages

## 3. Verification

- [x] 3.1 Specs: 50/50 SRL declared as without owners, foreign owner, indirect owner, incomplete chain, waiting and RFI re-plan; `make check` passes
