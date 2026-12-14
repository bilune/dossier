# review-console Specification

## Purpose

Server-rendered screens where a tenant's reviewers work cases, open the evidence behind each check and record their decisions.

## Requirements

### Requirement: Reviewer sign-in scoped to a tenant

The console SHALL require a sign-in with an active API key of a tenant and a reviewer name, and
SHALL show and change only that tenant's cases.

#### Scenario: Another tenant's case

- **WHEN** a reviewer of one tenant opens a case of another tenant
- **THEN** the console answers not found

#### Scenario: Revoked key

- **WHEN** the API key a reviewer signed in with is revoked
- **THEN** the next console request asks the reviewer to sign in again

### Requirement: Case list and case page

The console SHALL list the tenant's cases by status and SHALL show for a case its checks with
outcome and reason, the reasons a derived check recorded, the cited evidence, the ownership graph
and the timeline.

#### Scenario: Case waiting for review

- **WHEN** a reviewer opens a case in `needs_review`
- **THEN** the page lists every check with its outcome and reason code and the decision's blockers

### Requirement: Click-to-source evidence

Every fact and document a check cites SHALL link to its source: a connector fact to its snapshot
record, a document fact to the document page with the cited span highlighted.

#### Scenario: Fact read from a document

- **WHEN** a reviewer opens a fact extracted from a document
- **THEN** the page shows the document page text with the fact's span highlighted and a link to the
  PDF at that page

### Requirement: Reviewer decisions recorded

A reviewer SHALL be able to approve or reject a case in `needs_review` with a reason, or request
information for chosen checks; each action SHALL be recorded as an append-only review with the
reviewer and reason, in the same transaction as the status change.

#### Scenario: Approve with a reason

- **WHEN** a reviewer approves a case in `needs_review` with a reason
- **THEN** the case is `approved`, a review records the reviewer and reason, and
  `submission.status_updated` is emitted

#### Scenario: Decision on a case not waiting for review

- **WHEN** a reviewer or `PUT /v1/submissions/{id}/status` tries to decide a case in `processing`
- **THEN** nothing changes and the request is refused

#### Scenario: Request information

- **WHEN** a reviewer requests information for a check with an RFI message
- **THEN** an RFI opened by the analyst is created, the case is `pending_rfi`, and the review
  references the RFI
