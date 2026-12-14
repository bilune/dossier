## 1. Package and checks

- [x] 1.1 Python package with uv, ruff, pyright strict, import-linter contracts and pytest
- [x] 1.2 `make` targets for Python lint, types and tests, wired into the gates

## 2. Connector runtime

- [x] 2.1 Connector contract, registry, memory sink and contract suite
- [x] 2.2 `system_echo` connector
- [x] 2.3 `ar_arca_ci` connector with the WSAA client and development certificate
- [x] 2.4 `connector_tasks` migration and the worker, with an integration test against Postgres

## 3. Simulator, LLM and document pipeline

- [x] 3.1 Source simulator with WSAA, constancia and failure injection
- [x] 3.2 LLM provider interface with fake and replay providers
- [x] 3.3 Document pipeline health endpoint
