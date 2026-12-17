# apps/web

Rails 8.1 control plane: public API, orchestration jobs (Solid Queue in the primary database) and
the review console. Root conventions in [../../AGENTS.md](../../AGENTS.md) apply.

## Layout

| Path | Contents |
|---|---|
| `app/controllers/api/v1/` | Public API; every controller inherits `Api::V1::BaseController` (API key and tenant scope) |
| `app/controllers/console/` | Review console (`/console`): server-rendered pages a reviewer signs into with a tenant API key; every page runs in the tenant scope |
| `app/views/console/`, `app/helpers/`, `app/assets/stylesheets/` | Console views, view helpers and stylesheet (plain CSS, no build step) |
| `app/jobs/` | Owner-run jobs; recurring ones are scheduled in `config/recurring.yml` |
| `app/services/` | Plain objects for work that is neither a model nor a job (webhook sender, check planner and evaluator, case decider, document facts, entity resolver and profile, derivations of derived checks, the people of a case, the relationship graph) |
| `app/serializers/` | JSON representations of API resources, matching `contracts/openapi/v1.yaml` |
| `lib/dossier/` | Framework-free code: redactor, JSON log formatter, tenant scope, CUIT, names, public IDs, country pack loader, rule pack interpreter |
| `db/migrate/` | The only writer of the schema; `db/structure.sql` is the dump |
| `db/grants.sql` | Privileges of `dossier_api`; Rails dumps without privileges, so they live here |
| `spec/` | RSpec; request specs validate responses against `contracts/openapi/v1.yaml` |

## Commands

From the repository root, with `make up` running: `make test-ruby`, `make lint-ruby`.

## Conventions

- Tenant-owned tables get a row-level security policy for `dossier_api` and a line in `db/grants.sql`.
- POST endpoints that create or change resources declare `idempotent :action` (`Idempotency-Key`).
- Requests never enqueue Solid Queue jobs: they write a tenant-owned row (outbox event, connector
  task) that an owner-run job picks up (ADR 0020).
- Never log identifiers; `Dossier::Redactor` masks CUIT, CUIL and DNI, and the collector masks again.
