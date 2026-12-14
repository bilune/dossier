# Design

## Derived checks

`checks.yaml` entries may declare `documents` (types read) and `derivation` (a module under
`Derivations`), besides connector `inputs`. Such a check is planned in `pending`. Each
`SubmissionRun.advance!` first starts the pending checks whose document types have no pending upload:
it resolves their inputs, stores them, moves them to `running` and dispatches their tasks. The
evaluator then waits for those tasks, calls the derivation and captures
`{"kind": "derived", "documents": [...], "inputs": {...}, "signals": {...}}`. Signals are captured,
so a replay never re-runs a derivation. A connector input that did not answer still leaves the check
unverified before any rule runs.

Rules match `{ signal: <name>, is: <value> }` (the signal equals the value) or `{ signal: <name> }`
(the signal is present and not empty or false).

An RFI answer restarts the document checks of its types and moves every derived check reading one of
them back to `pending` with a new attempt, so it reads the new documents. An answered optional type
that had no document check gets one. A pending check whose documents have all settled is stuck; the
repair advances the case, which starts it.

## Ownership

`Derivations::Ownership` reads the current share register (extracted only) and acta, the
submission's declaration and the policy threshold. Holders come from the register's grounded rows:

- a DNI holder is a natural person;
- a CUIT holder with a foreign prefix (`ownership.foreign_cuit_prefixes`) is a foreign company: the
  chain stops there;
- another CUIT holder is resolved through the owner relationships the tenant can see for that company
  (#35), taken from the latest document that listed its owners; with none, the chain is incomplete;
- a holder without identifier or percentage leaves the chain incomplete.

Shares multiply along a path and add across paths, five levels at most; a company already on the path
is a cycle and leaves the chain incomplete. Natural persons whose total is at least the threshold are
the beneficial owners. With none, the officers in force on the reference date are the senior managing
officials. The declaration matches when its DNIs equal the beneficial owners' DNIs.

Signals: `register` (`extracted` or `missing`), `foreign_owners`, `incomplete_holders`,
`beneficial_owners`, `senior_managing_officials`, `natural_person_identified`, `declaration`
(`present` or `missing`), `declaration_matches`.

## Declaration

`POST /v1/submissions` accepts `declared_beneficial_owners`: up to 20 `{name, dni}`; absent means no
declaration. It is stored on the submission and returned by `GET /v1/submissions/{id}`.
