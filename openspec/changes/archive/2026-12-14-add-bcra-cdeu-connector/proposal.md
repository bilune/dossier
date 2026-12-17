Issue: #15

# Proposal

## Why

Credit situation is not available to checks.

## What Changes

- `ar_bcra_cdeu` connector for the BCRA Central de Deudores REST API (AR-BCRA-CDEU), no
  authentication, for an `ar.cuit` or `ar.cuil`:
  - `credit.debts` (`GET /Deudas/{id}`, latest period): the worst situation across lenders mapped to
    a canonical `credit.status` (1 `normal`, 2 `special_watch`, 3 `substandard`, 4
    `high_insolvency_risk`, 5 `irrecoverable`, 6 `irrecoverable_technical`, raw value kept in
    `country_ext.ar.situacion`), total debt in pesos, maximum days late, and one `credit.lender` fact
    per lender.
  - `credit.rejected_checks` (`GET /Deudas/ChequesRechazados/{id}`): count, unpaid count and one
    `credit.rejected_check` fact per check with its cause.
  - A 404 ("no data for the identification") is an `ok` answer with `credit.reported` false or a zero
    count, with the 404 body as its snapshot. 429 is `rate_limited`, 5xx `unavailable`, an unreadable
    body `parse_error`.
- The simulator serves both endpoints from synthetic debtors under
  `/bcra/CentralDeDeudores/v1.0`, with failure injection under service `bcra`.

## Capabilities

### Modified Capabilities

- `connector-runtime`: BCRA Central de Deudores lookups.
- `source-simulator`: simulated Central de Deudores.

## Impact

`python/src/dossier/connectors/ar_bcra_cdeu`, the simulator, the worker registry,
`contracts/capabilities.json`.
