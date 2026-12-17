Issue: #13

# Proposal

## Why

Apocryphal invoice issuers are not screened.

## What Changes

- A mirror framework for bulk sources: a feed downloads the whole list, the raw file is stored in
  the evidence store, its records are loaded under a new load and the source's current-load pointer
  moves to it in one transaction. A failed download, parse or store marks the load failed and leaves
  the pointer where it was. Lookups read only the current load, in one statement.
- Mirror lookup facts point at the stored list file as their snapshot, so their observation time is
  the download time, and carry the load's source date in `country_ext.source_date`.
- A mirror with no current load, or one older than its maximum age, answers `unavailable`
  (`mirror_empty`, `mirror_stale`); its health probe reports the same.
- `ar_arca_apoc`: feed for ARCA wsapoc `GetAll` through WSAA, and the `tax.apocryphal` capability for
  a CUIT or CUIL: listed yields `tax.apocryphal` true and `tax.apocryphal_since` (publication date);
  absent from a current list yields `tax.apocryphal` false.
- `dossier-mirrors` (`make mirrors`) refreshes every mirror or the named ones.
- The simulator serves wsapoc (`/arca/apoc`, `dummy` and `GetAll`) with failure injection under
  service `apoc`.

## Capabilities

### Modified Capabilities

- `connector-runtime`: mirrors and the APOC lookup.
- `source-simulator`: simulated wsapoc.

## Impact

New tables `mirror_loads`, `mirror_current`, `mirror_records` (Rails migration);
`python/src/dossier/connector_sdk/mirror.py`, `connectors/ar_arca_apoc`, `workers/mirrors.py`, the
simulator, `contracts/capabilities.json`, `Makefile`.
