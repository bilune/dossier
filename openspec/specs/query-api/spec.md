# query-api Specification

## Purpose

Read endpoints over facts, nodes, relationships and case history, limited to public rows and the tenant's own.

## Requirements

### Requirement: Read a company or person profile

`GET /v1/entities/{identifier}` and `GET /v1/persons/{identifier}` SHALL return the node's visible
identifiers and, per field, the current value with its sources and conflicts, and SHALL answer 404
when the tenant cannot see the node.

#### Scenario: Another tenant's company

- **WHEN** a company is known only from another tenant's documents
- **THEN** `GET /v1/entities/{identifier}` answers 404

#### Scenario: Public facts for everyone

- **WHEN** a company is known from a public source
- **THEN** every tenant reads its profile, each with only its own tenant facts added

### Requirement: Relationships with indirect ownership

`GET /v1/entities/{identifier}/relationships` SHALL return the current officers, owners and attorneys
visible to the tenant and, up to the requested depth, the owners of corporate owners with their
indirect percentage.

#### Scenario: Indirect owner

- **WHEN** a company owns 50% of the entity and a person owns 49% of that company
- **THEN** with depth 2 the person is listed with an indirect percentage of 24.5

### Requirement: Evidence and changes

`GET /v1/entities/{identifier}/facts` SHALL list every visible fact about the company with its
provenance, and `GET /v1/entities/{identifier}/changes` SHALL list the fields whose value changed
since a time or a submission's latest decision.

#### Scenario: Status changed after a decision

- **WHEN** a newer fact says the company is inactive after the submission was decided
- **THEN** `changes?since=<submission>` lists `entity.status` from `active` to `inactive`

### Requirement: Person roles and case history

`GET /v1/persons/{identifier}/roles` SHALL list the companies where the person holds a role, a share
or a power, and `GET /v1/submissions/{id}/history` SHALL list the case's status changes, decisions
and RFIs in time order.

#### Scenario: History of a case that asked for documents

- **WHEN** a case went to `pending_rfi` and was answered
- **THEN** its history shows the decision, the RFI opened and answered, and each status change

### Requirement: Reviews in the case history

`GET /v1/submissions/{id}/history` SHALL list each review with its action, reason, reviewer and
channel, in time order with the other events.

#### Scenario: Case decided by a reviewer

- **WHEN** a reviewer approved a case
- **THEN** its history shows the `review` event before the status change to `approved`
