## ADDED Requirements

### Requirement: Request a policy

A submission MAY name a policy of its country's pack in `policy_id` when it is created; running it
SHALL pin that policy instead of the country's default. A policy the deployed pack does not have
SHALL answer `422` naming the `policy_id` field.

#### Scenario: Auto-approve policy requested

- **WHEN** a client creates a submission with `policy_id` `pol_ar_auto_approve` and runs it
- **THEN** the submission is pinned to `pol_ar_auto_approve`

#### Scenario: Unknown policy

- **WHEN** a client creates a submission with `policy_id` `pol_ar_missing`
- **THEN** the API answers `422` with the field `policy_id`
