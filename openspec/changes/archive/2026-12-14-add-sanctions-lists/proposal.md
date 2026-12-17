Issue: #16

# Proposal

## Why

Sanctions screening has no data.

## What Changes

- Three list mirrors, each refreshed by its own feed and answering `screening.sanctions` for a
  `person.name` or `entity.name`:
  - `un_sc_list`: the UN Security Council consolidated list (XML), dated by `dateGenerated`.
  - `us_ofac_sdn`: the OFAC SDN list (`sdn.csv`, aliases from `a.k.a.` remarks).
  - `ar_repet`: RePET, which has no export, scraped from its HTML listing, dated by its
    "Actualizado al" line.
- Fuzzy Spanish name matching (`dossier.common.names`): accents, case, punctuation and particles are
  ignored, Spanish spelling variants (z/s, v/b, ll/y, silent h, c/qu/k, g/j) share a phonetic key, and
  names score by best token pairs, tolerating a missing middle name. A score of 0.85 or more is a
  hit. Mirrors index entries by phonetic token so a lookup only scores candidates.
- Each list answers `screening.sanctions_hits` (count, with the list in `country_ext.list`) and one
  `screening.sanctions_hit` per hit (list, entry id, listed name, matched name, score, programs).
- Capability routing `all`: the worker calls every connector of a capability catalogued with routing
  `all` and merges their facts and snapshots; if any of them does not answer `ok`, the task is
  `unavailable` (`list_unavailable`) so the check stays unverified (ADR 0008). The task's connector
  is the sorted, comma-joined list of names.
- The simulator serves the three lists from synthetic entries, with failure injection under `un`,
  `ofac` and `repet`.
- The PEP vendor named in the issue scope is #32.

## Capabilities

### Modified Capabilities

- `connector-runtime`: sanctions lists, name matching, routing `all`.
- `source-simulator`: simulated sanctions lists.

## Impact

`python/src/dossier/common/{names.py,catalog.py}`, `connectors/{un_sc_list,us_ofac_sdn,ar_repet}`,
`workers/connector_worker.py`, the simulator, the mirror job, `contracts/capabilities.json`.
