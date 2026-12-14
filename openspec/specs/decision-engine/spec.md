# decision-engine Specification

## Purpose

How a country rule pack turns captured check inputs into outcomes and a case decision, records the decision for exact replay, and lists the information to request from the applicant.

## Requirements

### Requirement: Evaluate checks with the rule pack

Check outcomes SHALL come from the country's rule pack (`ar/rules@0.1`): ordered rules over the
check's captured inputs, first match wins, every rule list ending with an unconditional rule. A
connector input that did not answer SHALL leave the check `unverified` before any rule runs, and a
compared value of the wrong type SHALL give `source_error`.

#### Scenario: Inactive business

- **WHEN** the tax status input answers `ok` with `entity.status` `inactive`
- **THEN** `business_existence` fails with `entity_inactive`

#### Scenario: Malformed credit value

- **WHEN** the rejected checks input carries a non-integer unpaid count
- **THEN** `credit_signal` is `unverified` with `source_error`

### Requirement: Decide the case from check outcomes

The decider SHALL return `rejected` when a check failed on a reason the pack lists as a hard fact,
`approved` only when the policy enables auto-approve and every auto-approve condition holds,
`pending_rfi` when there are RFI items and RFIs are allowed, and `needs_review` otherwise, with the
blockers that prevented approval. Whether RFIs were allowed SHALL be recorded for replay.

#### Scenario: Auto-approve disabled

- **WHEN** every condition holds but the policy disables auto-approve
- **THEN** the decision is `needs_review` with blocker `auto_approve_disabled`

#### Scenario: Gaps the applicant can fill

- **WHEN** a document check fails on `poder_expired` and RFIs are allowed
- **THEN** the decision is `pending_rfi` with item `rfi.poder_expired`

### Requirement: Auto-approve requires every condition of the Argentine pack

Auto-approve SHALL require: `business_existence`, `apocryphal_invoicer`,
`applicant_authorization`, `control_proof`, `ownership` and `watchlists` passed; every document
check passed; an `ar_arca_ci` `entity.status` fact with confidence at least 0.95 observed within 24
hours of the evaluation time; and an SA, SRL or SAS entity type.

#### Scenario: All conditions

- **WHEN** the policy enables auto-approve and every condition holds
- **THEN** the decision is `approved`

#### Scenario: One condition missing

- **WHEN** any single condition fails, such as an `entity.status` fact observed 25 hours earlier
- **THEN** the decision is `needs_review` naming that condition

### Requirement: Record and replay decisions

Each decision SHALL be stored append-only with the rule pack version, policy, evaluation time,
every check's inputs and outcome and their SHA-256. Replaying a record SHALL re-evaluate every check
from its recorded inputs and give the same outcome; a record of another rule pack version SHALL be
refused.

#### Scenario: Replay

- **WHEN** a recorded decision is replayed after the facts table changed
- **THEN** the replayed outcome and check outcomes equal the recorded ones

### Requirement: Generate RFI items for gaps

Every non-rejected decision SHALL carry one RFI item per check that did not pass and whose reason
has an entry in the pack's RFI messages, with a machine code, the check, the document type and a
Spanish message.

#### Scenario: Expired poder

- **WHEN** `document_poder` fails with `poder_expired`
- **THEN** the decision carries item `rfi.poder_expired` for `document_poder`

### Requirement: Rules over derived signals

A derived check's rules SHALL match on its captured signals: `is` compares a signal with a value,
and a bare `signal` holds when the signal is present and not empty or false. An RFI message MAY name
the document type its item requests.

#### Scenario: Ownership gap requests the register

- **WHEN** `ownership` warns with `bo_declaration_mismatch`
- **THEN** the RFI item `rfi.bo_declaration_mismatch` requests `registro_acciones`
