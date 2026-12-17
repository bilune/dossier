SHELL := bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help
MAKEFLAGS += --no-builtin-rules --no-print-directory

# Tools pinned in mise.toml take precedence over anything else on PATH.
# libpq is keg-only; Rails needs its pg_dump for db/structure.sql.
export PATH := $(shell mise bin-paths 2>/dev/null | paste -sd: -):$(shell brew --prefix libpq 2>/dev/null)/bin:$(PATH)

# TITLE and BODY are free text. They never reach the environment or nested makes (git hooks run
# make), where Make would expand them; recipes read them raw through `arg`, single-quoted for the shell.
unexport TITLE BODY

# Loads .env with shell semantics, as Docker Compose does, for recipes that talk to the stack.
DOTENV = if [ -f .env ]; then set -a; . ./.env; set +a; fi;

MAKEOVERRIDES =
arg = '$(subst ','\'',$(value $(1)))'

##@ Setup

.PHONY: bootstrap
bootstrap: ## Install pinned tools, git hooks, Ruby gems and the Python environment (idempotent)
	mise trust --quiet mise.toml
	mise install
	mise exec -- lefthook install
	cd apps/web && mise exec -- bundle install --quiet
	cd python && mise exec -- uv sync --quiet --locked

##@ Quality

.PHONY: check-fast
check-fast: lint-scripts test-scripts forbidden-terms docs-check spec-check contracts-check lint-py test-py ## Fast checks to run after every change (target: under 60 s)

.PHONY: check
check: check-fast lint-ruby test-ruby test-py-integration evals ## Full local gate to run before opening a PR (needs make up)

.PHONY: evals
evals: ## Score extraction on the synthetic dataset against evals/thresholds.json; fails on a breach
	$(PY) dossier-evals

.PHONY: ci
ci: ## Full gate on a clean tree; records the commit it passed on for make pr and make merge
	scripts/run_ci.sh

.PHONY: ci-gate
ci-gate: check secrets-history

.PHONY: lint-scripts
lint-scripts: ## Lint workflow scripts
	shellcheck scripts/*.sh
	python3 -m py_compile scripts/*.py

.PHONY: test-scripts
test-scripts: ## Unit-test workflow scripts
	python3 -m unittest discover -s scripts/tests

.PHONY: forbidden-terms
forbidden-terms: ## Fail if any tracked file contains a term that does not belong in the repository
	python3 scripts/check_forbidden_terms.py

.PHONY: secrets-history
secrets-history: ## Scan the whole git history for secrets
	gitleaks git --no-banner --redact .

.PHONY: docs-check
docs-check: ## Lint Markdown, check links, ADR records and index, and what AGENTS.md files document
	python3 scripts/adr.py check
	python3 scripts/check_docs.py
	markdownlint-cli2

.PHONY: spec-check
spec-check: ## Validate every OpenSpec spec and change in strict mode
	openspec validate --all --strict --no-interactive

##@ Local stack

.PHONY: up
up: ## Start Postgres, the evidence store, the collector and Grafana (localhost:3001)
	docker compose up -d --wait db s3 otel-collector lgtm
	docker compose run --rm s3-setup

.PHONY: down
down: ## Stop the local stack (data volumes are kept)
	docker compose down

.PHONY: psql
psql: ## Open psql on the development database
	docker compose exec db psql -U dossier -d dossier_development

.PHONY: logs
logs: ## Follow the local stack logs
	docker compose logs -f

.PHONY: db-roles
db-roles: ## Re-apply the cluster-wide roles on an existing database volume
	docker compose exec -T db psql -U dossier -d postgres -f /docker-entrypoint-initdb.d/02-roles.sql

##@ Rails

.PHONY: test-ruby
test-ruby: ## Rebuild the test database from migrations, check the committed dump, run the Rails specs (needs make up)
	@# SCHEMA points away from the committed dump so db:migrate runs every migration instead of loading it.
	@# DATABASE_URL would redirect db:drop to another database.
	mkdir -p tmp && rm -f tmp/structure-from-migrations.sql
	$(DOTENV) cd apps/web && env -u DATABASE_URL -u PRIMARY_DATABASE_URL RAILS_ENV=test \
	  SCHEMA=$(CURDIR)/tmp/structure-from-migrations.sql bin/rails db:drop db:create db:migrate db:schema:dump
	diff -u apps/web/db/structure.sql tmp/structure-from-migrations.sql || \
	  { echo "apps/web/db/structure.sql is stale: run the migrations and commit the dump"; exit 1; }
	$(DOTENV) cd apps/web && bundle exec rspec

.PHONY: lint-ruby
lint-ruby: ## RuboCop, Brakeman and bundler-audit for apps/web
	cd apps/web && bundle exec rubocop && bundle exec brakeman -q --no-pager && bundle exec bundler-audit check

##@ Contracts

# Pydantic models generated from contracts/schemas (ADR 0012), formatted like the rest of python/.
CODEGEN = datamodel-codegen --input ../contracts/schemas --input-file-type jsonschema \
  --output-model-type pydantic_v2.BaseModel --target-python-version 3.14 --use-annotated \
  --field-constraints --use-standard-collections --use-union-operator --use-title-as-name \
  --enum-field-as-literal all --strict-types str int float bool datetime --disable-timestamp --no-formatters

.PHONY: contracts
contracts: ## Regenerate the Python models from contracts/schemas
	$(PY) $(CODEGEN) --output src/dossier/contracts
	$(PY) ruff format --quiet src/dossier/contracts
	$(PY) ruff check --quiet --fix src/dossier/contracts

.PHONY: contracts-check
contracts-check: ## Fail when the generated Python models differ from contracts/schemas
	rm -rf tmp/contracts && mkdir -p tmp
	$(PY) $(CODEGEN) --output ../tmp/contracts
	$(PY) ruff format --quiet --no-cache --config pyproject.toml ../tmp/contracts
	$(PY) ruff check --quiet --no-cache --config pyproject.toml --fix ../tmp/contracts
	diff -ru --exclude=__pycache__ python/src/dossier/contracts tmp/contracts || \
	  { echo "python/src/dossier/contracts is stale: run make contracts and commit the result"; exit 1; }

##@ Python

PY = cd python && uv run --quiet --locked
ARCA_DEV = DOSSIER_ARCA_CREDENTIALS_DIR=$(CURDIR)/.local/arca

.PHONY: lint-py
lint-py: ## Ruff, pyright and import-linter for python/
	$(PY) ruff format --check .
	$(PY) ruff check .
	$(PY) pyright
	$(PY) lint-imports

.PHONY: test-py
test-py: ## Python unit tests
	$(PY) pytest -q

.PHONY: test-py-integration
test-py-integration: ## Python tests against the local stack (needs make up and make test-ruby)
	$(DOTENV) $(PY) pytest -q -m integration

.PHONY: sim
sim: ## Run the source simulator on :8090 (creates the development ARCA certificate)
	$(PY) env $(ARCA_DEV) python -m dossier.connectors.ar_arca
	$(PY) env $(ARCA_DEV) dossier-sim

.PHONY: worker
worker: ## Run the connector worker against the local stack and the simulator
	$(DOTENV) $(PY) env $(ARCA_DEV) dossier-worker

.PHONY: mirrors
mirrors: ## Refresh the bulk-source mirrors from the simulator (SOURCES="..." for some of them)
	$(DOTENV) $(PY) env $(ARCA_DEV) dossier-mirrors $(SOURCES)

.PHONY: docpipe
docpipe: ## Run the document pipeline service on :8091
	$(PY) dossier-docpipe

.PHONY: demo
demo: ## Run four narrated cases end to end against the simulator (needs make up)
	$(DOTENV) $(PY) dossier-demo

.PHONY: synth
synth: ## Regenerate the synthetic documents, labels and scenarios in fixtures/synthetic
	$(PY) dossier-synth

##@ Decisions

.PHONY: adr-new
adr-new: ## Create the next ADR: make adr-new TITLE="Use X for Y"
	@test -n $(call arg,TITLE) || { echo 'usage: make adr-new TITLE="Use X for Y"' >&2; exit 2; }
	python3 scripts/adr.py new $(call arg,TITLE)

.PHONY: adr-index
adr-index: ## Regenerate docs/adr/index.md
	python3 scripts/adr.py index

##@ Workflow

.PHONY: review
review: ## Run a Codex review of this branch and post it on its PR
	scripts/review.sh

.PHONY: pr
pr: ## Open a PR after the gates pass: make pr TITLE="type(scope): subject" BODY=tmp/pr-body.md
	scripts/pr.sh $(call arg,TITLE) $(call arg,BODY)

.PHONY: merge
merge: ## Re-check every gate and rebase-merge this branch's PR
	scripts/merge.sh

.PHONY: spec-archive
spec-archive: ## Archive a finished OpenSpec change and sync its issue: make spec-archive NAME=change-name
	@test -n "$(NAME)" || { echo 'usage: make spec-archive NAME=change-name' >&2; exit 2; }
	openspec validate "$(NAME)" --type change --strict --no-interactive
	archived="$$(openspec archive "$(NAME)" -y --json | jq -r .archive.archivedAs)" && \
	  python3 scripts/sync_tasks.py "openspec/changes/archive/$$archived"

.PHONY: sync-tasks
sync-tasks: ## Mirror this branch's OpenSpec tasks.md into the linked issues (DRY_RUN=1 to preview)
	python3 scripts/sync_tasks.py $(if $(DRY_RUN),--dry-run) --base origin/main

.PHONY: help
help: ## List targets
	@awk 'BEGIN {FS = ":.*## "} /^##@/ {printf "\n%s\n", substr($$0, 5)} /^[a-z][a-z0-9-]*:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
