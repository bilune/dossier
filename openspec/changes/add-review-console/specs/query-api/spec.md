## ADDED Requirements

### Requirement: Reviews in the case history

`GET /v1/submissions/{id}/history` SHALL list each review with its action, reason, reviewer and
channel, in time order with the other events.

#### Scenario: Case decided by a reviewer

- **WHEN** a reviewer approved a case
- **THEN** its history shows the `review` event before the status change to `approved`
