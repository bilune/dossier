Issue: #35

# Proposal

## Why

Facts about the same company or person from different sources are not linked. A CUIT from ARCA, an
officer listed by IGJ and the same officer named in an acta are unrelated rows, and extracted
document values are not facts at all.

## What Changes

- Every grounded value of an extracted document becomes a tenant-scoped fact (source `document`)
  that cites the document and the span it was read from. The country pack maps each document type's
  fields to canonical fields (`country_packs/ar/document_facts.yaml`).
- Entity resolution keyed on identifiers: CUIT for companies; DNI, CUIL or a person's CUIT for people
  (the CUIL embeds the DNI). Each fact's subject resolves to one company node (`entities`) or person
  node (`persons`) with all its identifiers (`identifiers`).
- Officer, owner and attorney facts (IGJ, acta, share register, poder) become scoped
  `relationships` between nodes, with role, percentage, powers, validity and the fact they came
  from.
- A party named without an identifier is never merged: when its normalized name matches a person
  already related to the same company, a `resolution_proposals` row records the candidate.
- An entity profile reads every visible fact of a node: per field, the latest value of each source;
  differing values are reported as a conflict with both facts and their sources.

## Capabilities

### New Capabilities

- `entity-resolution`: document facts, nodes, identifiers, relationships, proposals and profiles.

### Modified Capabilities

None.

## Impact

`apps/web` (migration, models, resolver and profile services, extraction and collection jobs,
`Dossier::Names`), `country_packs/ar` (document fact mapping).
