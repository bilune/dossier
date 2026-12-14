## ADDED Requirements

### Requirement: Mirrors are refreshed on a schedule

The worker SHALL refresh each bulk mirror whose current load is missing or older than its refresh
interval, a quarter of the connector's maximum age, checking every five minutes. A failed refresh
SHALL keep the previous load and be retried on the next check, and a refresh held by another process
SHALL be skipped.

#### Scenario: Stale mirror refreshed

- **WHEN** a mirror's current load is older than its refresh interval
- **THEN** the next check loads a new copy and makes it current

#### Scenario: Fresh mirror left alone

- **WHEN** a mirror's current load is newer than its refresh interval
- **THEN** the check does not download the list

#### Scenario: Failed refresh retried

- **WHEN** a refresh fails
- **THEN** the previous load stays current and the next check tries again
