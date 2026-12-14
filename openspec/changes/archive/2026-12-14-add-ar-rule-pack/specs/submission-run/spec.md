## MODIFIED Requirements

### Requirement: Evaluate the check and finish the run

When every input of a running check is settled the check SHALL be evaluated by the rule pack and its
inputs stored, and once every check of a case in `processing` or `needs_review` is completed the case
SHALL be decided by the rule pack and the decision recorded. Facts, outcome, decision and status
change SHALL commit together.

#### Scenario: Active business

- **WHEN** every check is completed, none failed on a hard fact and auto-approve is off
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
