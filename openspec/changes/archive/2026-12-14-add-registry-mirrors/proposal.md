Issue: #14

# Proposal

## Why

Registry existence and IGJ authorities cannot be checked.

## What Changes

- `ar_rns` mirror of the Registro Nacional de Sociedades (AR-RNS-BULK): a CKAN feed downloads the
  latest CSV resource of the dataset, dated by the dataset's `metadata_modified`. Capability
  `entity.registration` for an `ar.cuit`: legal name, company type, incorporation date, registration
  number, fiscal and legal address with the fiscal address status.
- `ar_igj` mirror of the IGJ datasets (AR-IGJ-BULK): a CKAN feed downloads the latest ZIP with
  `entidades.csv` and `autoridades.csv`. Capabilities `entity.officers` for an `ar.cuit` (one
  `entity.officer` fact per authority, with name, role and DNI) and `person.roles` for an `ar.dni`
  (one `person.role` fact per company where the person is an authority, listing its roles there), the reverse person search.
- A mirror lookup can answer `not_found` (with the list file as its snapshot): a CUIT absent from RNS
  or IGJ, or a DNI without IGJ roles.
- The simulator serves a CKAN `package_show` and the dataset files under `/datos`, with failure
  injection under services `rns` and `igj`.

## Capabilities

### Modified Capabilities

- `connector-runtime`: RNS and IGJ lookups; mirror not-found answers.
- `source-simulator`: simulated CKAN datasets.

## Impact

`python/src/dossier/connectors/{ckan.py,ar_rns,ar_igj}`, `connector_sdk/mirror.py`, the simulator,
the worker registry, the mirror job, `contracts/capabilities.json`.
