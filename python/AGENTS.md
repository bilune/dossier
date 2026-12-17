# python

Data plane: connectors, the source simulator, the connector worker, the LLM gateway and the document
pipeline, in one `dossier` package. Root conventions in [../AGENTS.md](../AGENTS.md) apply.

## Layout

| Path | Contents |
|---|---|
| `src/dossier/connector_sdk/` | Connector contract, registry, resilience guard and its Postgres state, evidence and memory sinks, mirrors of bulk sources, contract suite |
| `src/dossier/connectors/` | One module or package per source (`ar_arca_ci`, `ar_arca_a13`, ...); `ar_arca` holds the shared WSAA and SOAP plumbing, `ckan.py` the open-data portal downloads, `sanctions` the list mirrors, `vnd_screening` the PEP and adverse media vendor |
| `src/dossier/sim/` | Source simulator (FastAPI) and its synthetic dataset; never imported by production code |
| `src/dossier/synth/` | Synthetic dataset generator (`make synth`): companies on top of the simulator dataset, PDF documents with labels, `scenarios.yaml`; never imported by production code |
| `src/dossier/workers/` | Connector worker claiming `connector_tasks`; mirror refresh job (`dossier-mirrors`) |
| `src/dossier/llm/` | Provider protocol, fake, replay and recording providers |
| `src/dossier/docpipe/` | Document pipeline service: PDF reading, instant validation, classifier, extraction schemas (constancia, DNI, estatuto, acta, registro, poder), grounding verifier and Argentine validators, fake model responders (`DOSSIER_LLM_MODE` picks fake or replay) |
| `src/dossier/demo/` | `make demo`: starts the services on a fresh `dossier_demo` database and runs four narrated cases through the public API |
| `src/dossier/evals/` | Extraction evals: per-field scorer and the `make evals` runner over `fixtures/synthetic/` |
| `src/dossier/contracts/` | Pydantic models generated from `contracts/schemas` by `make contracts`; never edit by hand |
| `src/dossier/common/` | Settings (`DOSSIER_` prefix), JSON logging with redaction, telemetry and span redaction, CUIT check digit, DNI barcode payload, capability catalog, Spanish name matching |
| `tests/unit/`, `tests/integration/` | Integration tests need `make up` and are marked `integration` |

## Running

From the repository root: `make sim` (simulator on :8090, creates the development certificate in
`.local/arca/` on first run), `make worker`, `make docpipe`.

## Conventions

- A new connector implements `Connector`, declares golden records and passes `contract_suite`
  (golden records, outcomes and `check_guard`) against the simulator.
- Connectors never retry, cache or break circuits: the worker calls them through `Guard`.
- Bulk sources are mirrors: a `Feed` downloads and parses the list for `mirror.refresh`, and the lookup connector answers through `Mirror`, citing the list file.
- Import boundaries are checked by import-linter (`[tool.importlinter]` in `pyproject.toml`).
