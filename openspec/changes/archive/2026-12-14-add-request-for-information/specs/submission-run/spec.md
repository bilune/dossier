## MODIFIED Requirements

### Requirement: Evaluate the check and finish the run

When every input of a running check is settled the check SHALL be evaluated by the rule pack and its
inputs stored, and once every check of a case in `processing` or `needs_review` is completed the case
SHALL be decided by the rule pack and the decision recorded. Facts, outcome, decision and status
change SHALL commit together. A decision whose inputs did not change SHALL change nothing.

#### Scenario: Active business

- **WHEN** every check is completed, none failed on a hard fact, nothing is left to ask the applicant and auto-approve is off
- **THEN** the submission moves to `needs_review`

#### Scenario: Unknown business

- **WHEN** the constancia reports the CUIT as not found
- **THEN** `business_existence` fails with `entity_not_found` and the submission moves to `rejected`

#### Scenario: Source down

- **WHEN** the tax status task completes as `unavailable`
- **THEN** the check is `unverified` with `source_unavailable` and the case still reaches a status

#### Scenario: Recovery with auto-approve

- **WHEN** auto-approve is enabled, every other condition holds and the re-check finds the CUIT active
- **THEN** the submission moves from `needs_review` to `approved`

### Requirement: No case stuck in processing

Every case in `processing` SHALL have an uncollected task, a pending document or a timer, and every
case in `pending_rfi` SHALL have an open RFI. A periodic checker SHALL repair a case in `processing`
by dispatching missing tasks and advancing it, and SHALL move a case in `pending_rfi` without an open
RFI to `needs_review`. It SHALL report at error level a case found stuck again after a repair.

#### Scenario: Settled but undecided case

- **WHEN** a case in `processing` has every check completed but was never decided
- **THEN** the checker decides it and records the repair

#### Scenario: Waiting on nothing

- **WHEN** a case is in `pending_rfi` without an open RFI
- **THEN** the checker moves it to `needs_review`
