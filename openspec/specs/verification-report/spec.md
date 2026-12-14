# verification-report Specification

## Purpose

The printable report of a decided case: verified company data, people, beneficial owners, checks and decision history, each statement with its source and time.

## Requirements

### Requirement: Printable report of a decided case

`GET /v1/submissions/{id}/report` SHALL return an HTML report in the pack's language with the
company's verified data, its officers, owners and attorneys, its beneficial owners, every check with
outcome and evidence, the decision history, and the rule pack and policy versions; a case without a
decision, or with checks running again, SHALL answer 409.

#### Scenario: Approved case

- **WHEN** a client asks for the report of an approved case
- **THEN** the report shows the company's legal name, every check with its outcome, and the
  decision and status changes in time order

#### Scenario: Case not decided yet

- **WHEN** a client asks for the report of a case in `processing` without a decision
- **THEN** the API answers 409 `not_decided`

### Requirement: Only verified facts, each with source and time

Every fact in the report SHALL show its source and timestamp, a field whose sources disagree
SHALL be left out with only its name listed, and nothing read from a document the
applicant-authorization check could not tie to the company SHALL appear.

#### Scenario: Conflicting sources

- **WHEN** the registry and the estatuto report different legal names
- **THEN** the report does not show either name and lists the field as excluded

#### Scenario: Document fact

- **WHEN** a field was read from a document
- **THEN** its citation names the document type, its ID, the page and the time it was read

#### Scenario: Acta of another company

- **WHEN** the applicant-authorization check finds that the acta names another company
- **THEN** the acta's officers do not appear in the report
