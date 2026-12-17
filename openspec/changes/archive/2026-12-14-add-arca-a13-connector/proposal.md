Issue: #12

# Proposal

## Why

Officer DNIs cannot be resolved to CUIT/CUIL, so their credit and screening checks have no key.

## What Changes

- `ar_arca_a13` connector for padrón A13 (AR-ARCA-A13) through WSAA: `person.tax_ids` (DNI to its
  CUIT/CUIL keys, `getIdPersonaListByDocumento`) and `person.identity` (name, DNI, birth date, key
  status and deceased flag by CUIL or CUIT, `getPersona`). A13's "no such person" fault is a
  `not_found` with its snapshot.
- WSAA, SOAP and the development certificate move to a shared `connectors/ar_arca` package; the
  `dummy` health probe is shared.
- The simulator serves `/arca/a13` with ticket checks for `ws_sr_padron_a13`, from a synthetic
  people dataset, with failure injection under service `a13`. Its ARCA routes move to their own
  module.
- `contracts/capabilities.json` lists every capability with the identifier schemes a task may use,
  the fact fields an `ok` result may carry and its routing, validated by
  `contracts/schemas/capability_catalog.json`. A test keeps registered connectors and the catalog in
  step; the planner (#21) builds tasks from it.

## Capabilities

### Modified Capabilities

- `connector-runtime`: A13 lookups; the capability catalog.
- `source-simulator`: simulated padrón A13.

## Impact

`python/src/dossier/connectors`, `python/src/dossier/sim`, `python/src/dossier/workers`,
`python/src/dossier/connector_sdk/deadline.py`, `contracts/`, `Makefile`.
