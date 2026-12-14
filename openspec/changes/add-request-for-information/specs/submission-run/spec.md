## MODIFIED Requirements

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
