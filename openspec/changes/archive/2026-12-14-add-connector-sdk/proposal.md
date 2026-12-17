Issue: #5

## Why

Every source check runs in Python against a local simulator, but there is no Python package, connector
contract, simulator or worker yet, so no connector can be built or tested.

## What Changes

- A `dossier` Python package under `python/` (uv, ruff, pyright strict, import-linter, pytest).
- The connector contract from the reference architecture (manifest, request, result, facts with
  snapshot provenance), a registry, and a contract suite every connector runs.
- Two connectors: `system_echo` and `ar_arca_ci` (ARCA constancia de inscripción through WSAA, with a
  CMS-signed login ticket request).
- A source simulator (FastAPI) serving WSAA `loginCms` and the constancia `dummy` and `getPersona_v2`
  operations over synthetic taxpayers, with failure injection under `/_control`.
- An LLM provider interface with fake and replay providers only (ADR 0014).
- A connector worker that claims `connector_tasks` rows with `FOR UPDATE SKIP LOCKED`, and the Rails
  migration that creates the table.
- A document pipeline service with only a health endpoint.

Out of scope: dispatching tasks from Rails, retries and circuit breaking, evidence store writes, live
LLM providers.

## Capabilities

### New Capabilities

- `connector-runtime`: connector contract, registry, contract suite, outcome classification, worker.
- `source-simulator`: simulated ARCA services and failure injection.
- `llm-gateway`: provider interface, fake and replay providers.

### Modified Capabilities

None.

## Impact

New `python/` tree, a Rails migration, `make` targets for Python checks, `.local/` for development
certificates (gitignored).
