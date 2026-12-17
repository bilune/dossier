Issue: #32

# Proposal

## Why

People are not screened for PEP status or adverse media.

## What Changes

- A `vnd_screening` connector for a simulated screening vendor's REST API (API key header). It answers
  `screening.pep` and `screening.adverse_media` for a `person.name`, refined by an optional `ar.dni`
  or `person.birth_year`.
- The vendor returns scored candidates; the connector keeps those scoring at least 0.85 and drops a
  candidate whose DNI differs from the queried one or whose birth year is more than one year off.
- Facts: `screening.pep_hits` and one `screening.pep_match` per hit (vendor id, name, score, PEP
  category, position, period); `screening.adverse_media_hits` and one `screening.adverse_media_hit`
  per article (vendor id, name, score, headline, outlet, date, topics).
- Results are tenant-scoped (bought under one tenant's contract, ADR 0003) and never reused across
  tasks: no freshness windows.
- Outages, throttling and rejected credentials are `unavailable` or `rate_limited`, so the check
  stays unverified (ADR 0008).
- The simulator serves the vendor API from synthetic PEP and media entries, scoring with the shared
  Spanish name matcher, with failure injection under `vendor`.

## Capabilities

### Modified Capabilities

- `connector-runtime`: PEP and adverse media screening.
- `source-simulator`: simulated screening vendor.

## Impact

`python/src/dossier/connectors/vnd_screening`, `python/src/dossier/sim/vendor.py`, settings,
`contracts/capabilities.json`, the worker registry.
