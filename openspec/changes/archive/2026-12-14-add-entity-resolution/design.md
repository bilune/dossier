# Design

## Document facts

`DocumentFacts.record!(document)` runs in the extraction job's transaction when a document settles
as `extracted`. The pack file `country_packs/ar/document_facts.yaml` names, per document type:

- `subject`: the scheme and the extracted field holding the subject's identifier. Company documents
  fall back to the submission's CUIT when the field is not grounded or absent; a DNI document without
  a grounded number records nothing.
- `fields`: extracted field to canonical field, one fact per grounded value.
- `lists`: a list to one canonical field, one fact per item whose value is the item's grounded
  fields, plus named scalar fields merged into each item (a poder's powers and validity).

Facts are `scope: tenant`, `source: document`, `document_id`, `document_span` (per extracted field,
page and character span), confidence 0.9 (grounded by the verifier, read by a model) and
`observed_at` the upload time. Rejected and absent fields never become facts.

## Nodes and identifiers

`entities` and `persons` hold only a country and a primary identifier (`ar.cuit:<cuit>`,
`ar.dni:<dni>`). `identifiers` maps every known identifier to its node and is scoped like the fact it
was learned from, so a CUIL read from one tenant's document is never shown to another. A CUIT with a
person prefix (20, 23, 24, 27) and every CUIL resolve to the person of the embedded DNI; a person's
CUIT is stored as `ar.cuil`. Names never create or merge a node. IGJ document numbers count only when
their document type is DNI. Relationship facts of an unexpected shape are skipped.

Nodes carry no names or tenant data, so they are readable by the API role; everything descriptive
about them is a fact, an identifier or a relationship, all under row-level security. The API answers
404 for a node the caller sees nothing about (#25). Inserts skip conflicts (`ON CONFLICT DO NOTHING`)
with named binds, so neither the database log nor the SQL log ever carries an identifier.

## Relationships

`EntityResolver.resolve!(facts)` runs in the same transaction as the facts it reads, in the
collection job and the extraction job:

| Field | Subject | Relationship |
|---|---|---|
| `entity.officer` (IGJ or acta) | company | officer: role, mandate start and end |
| `person.role` (IGJ) | person | officer of `company_cuit`, one per role |
| `entity.owner` (share register) | company | owner: person or company holder, percentage |
| `entity.attorney` (poder) | company | attorney: powers, granted on, valid until |
| `person.tax_id` (A13) | person | no relationship; adds the CUIT or CUIL as an identifier |

Each relationship copies the fact's scope, tenant, source and observation time, and names the fact.
Relationships are a projection of facts: they never hold a value that is not in a fact.

## Proposals

A party without a grounded identifier is name-only. `Dossier::Names` compares names as order-free
token sets after removing accents, punctuation, Spanish particles and legal forms. When a name-only
party's tokens equal, or contain at least two tokens of, the name of a person already related to the
same company in a visible scope, a proposal records the candidate, the score (1.0 equal, 0.9
contained) and the fact. Proposals are scoped like the fact.

## Profiles and conflicts

`EntityProfile.for(node, tenant_id:)` reads public facts and the tenant's own, filtered in SQL and
again by row-level security when called inside a tenant scope. Per field it keeps the latest fact of
each source; names compare normalized, other values exactly. More than one distinct value is a
conflict: the profile lists every value with its facts, and both facts stay. Document addresses are
text and registry addresses structured, so documents assert `*_address_text` fields. The field's value is the
latest observation. Relationship fields are left to the relationships.
