# entity-resolution Specification

## Purpose

How facts from documents and sources resolve to company and person nodes, relationships, proposals and conflict-aware profiles.

## Requirements

### Requirement: Document values become facts

Every grounded field of an extracted document SHALL become a tenant-scoped fact with source
`document`, the document and the span it was read from, mapped to a canonical field by the country
pack. List items SHALL become one fact each. Rejected or absent fields SHALL NOT become facts.

#### Scenario: Extracted acta

- **WHEN** an acta with two grounded officers settles as extracted
- **THEN** two `entity.officer` facts about the submission's CUIT cite the document

#### Scenario: Rejected value

- **WHEN** an extracted field was rejected by the verifier
- **THEN** no fact is recorded for it

### Requirement: Resolve subjects on identifiers

Each fact's subject SHALL resolve to one company node by CUIT or one person node by DNI, where a
CUIL or a person's CUIT resolves to the person of its embedded DNI. Names SHALL never merge nodes.
Each identifier SHALL be visible only in the scope of the fact it was learned from.

#### Scenario: Same CUIT from three sources

- **WHEN** ARCA, IGJ and an uploaded document each assert facts about the same CUIT
- **THEN** all of them resolve to one company node

#### Scenario: CUIL and DNI

- **WHEN** a person is known by DNI from an acta and by CUIL from the padrón
- **THEN** both identifiers belong to one person node

### Requirement: Relationships with provenance

Officer, owner and attorney facts SHALL become relationships between nodes carrying role,
percentage, powers and validity, the fact they came from, its source and its scope.

#### Scenario: IGJ officer and acta officer

- **WHEN** IGJ and an acta both list the same DNI as an officer of a company
- **THEN** two officer relationships link that person node to the company, one public and one
  tenant-scoped

### Requirement: Name-only matches are proposed

A party named without an identifier SHALL NOT be merged into an existing node. When its normalized
name matches a person related to the same company in a visible scope, a proposal SHALL record the
candidate and a score.

#### Scenario: Holder without identifier

- **WHEN** a share register lists a holder whose identifier was not grounded and whose name equals
  an officer's
- **THEN** a proposal names that officer and no owner relationship is created

### Requirement: Conflicts keep both facts

An entity profile SHALL report, per field, the latest value of each visible source. When sources
disagree the field SHALL be marked as a conflict listing every value with its facts and sources;
no fact is overwritten.

#### Scenario: Legal name differs

- **WHEN** ARCA and an uploaded estatuto give different legal names for a CUIT
- **THEN** the profile marks `entity.legal_name` as a conflict listing both values and sources

#### Scenario: Another tenant's facts

- **WHEN** the profile is read for one tenant
- **THEN** facts recorded from another tenant's documents are not part of it
