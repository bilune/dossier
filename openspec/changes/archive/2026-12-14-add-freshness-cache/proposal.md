Issue: #10

# Proposal

## Why

Every check calls the source again even when a fresh answer from the same source exists.

## What Changes

- Manifests declare freshness windows per use (`decision`, `prefill`, `monitoring`); a use without
  a window is never served from cache.
- Connector tasks carry the `use` their answer serves (`connector_tasks.use`, optional `use` in
  `contracts/schemas/connector_task.json`, default `decision`).
- Before calling a connector, the worker looks for the latest `ok` result of the same connector,
  capability and identifiers in the same result scope: any tenant's for public results, only the
  task's tenant's for tenant results. When every snapshot it rests on was fetched within the use's
  window, the worker completes the task with that result, marked `cached`, without calling the
  source.
- `contracts/schemas/connector_result.json` gains an optional `cached` flag.

Out of scope: caching `not_found` answers, invalidation on demand.

## Capabilities

### Modified Capabilities

- `connector-runtime`: fresh results are reused within their scope.

## Impact

`python/src/dossier/workers`, `python/src/dossier/connector_sdk/contract.py`, `contracts/schemas`,
`contracts/examples`, `apps/web` (migration, `ConnectorTask.dispatch!`).
