## ADDED Requirements

### Requirement: Derived checks wait for their documents

A check that reads document types SHALL be planned `pending` and SHALL start, resolving and
dispatching its inputs, once none of its document types has a pending upload. It SHALL be evaluated
from signals its derivation computes, captured with its inputs. An RFI answer bringing one of its
types SHALL return it to `pending` with a new attempt.

#### Scenario: Register still extracting

- **WHEN** the run starts while the share register is pending extraction
- **THEN** `ownership` stays `pending` until the register settles, then completes

#### Scenario: New register in an RFI answer

- **WHEN** an RFI is answered with a new share register
- **THEN** `ownership` runs again on the new register
