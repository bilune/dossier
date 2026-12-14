## MODIFIED Requirements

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
