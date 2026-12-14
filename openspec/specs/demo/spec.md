# demo Specification

## Purpose

One command that shows the system working end to end against the simulator, on its own database.

## Requirements

### Requirement: Four cases end to end

`make demo` SHALL start the services it needs on a fresh demo database and run four cases through
the public API against the source simulator: an ARCA constancia outage that recovers, a complete case
under an auto-approve policy, a case routed to review and decided by an analyst, and a case whose
RFI the applicant answers. Runs SHALL pin the synthetic dataset's date as their reference date, so
the cases end the same way on any day.

#### Scenario: Fresh stack

- **WHEN** `make demo` runs after `make up`
- **THEN** the four cases end approved

#### Scenario: Second run

- **WHEN** `make demo` runs again
- **THEN** it starts from an empty demo database and the cases end the same way

### Requirement: Narrated results

The demo SHALL print each case's statuses, check outcomes and result, end with the review console,
each case's report and its trace, and exit non-zero when a case does not end as expected.

#### Scenario: Summary

- **WHEN** the four cases finish
- **THEN** the output lists each result and the console, report and trace locations

### Requirement: Cleanup

The demo SHALL stop every process it started when it finishes, fails or is interrupted.

#### Scenario: Interrupted run

- **WHEN** the run is interrupted with Ctrl-C
- **THEN** no simulator, pipeline, worker, jobs or web process it started keeps running
