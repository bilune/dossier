SHELL := bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help
MAKEFLAGS += --no-builtin-rules --no-print-directory

# Tools pinned in mise.toml take precedence over anything else on PATH.
export PATH := $(shell mise bin-paths 2>/dev/null | paste -sd: -):$(PATH)

# TITLE and BODY are free text. They never reach the environment or nested makes (git hooks run
# make), where Make would expand them; recipes read them raw through `arg`, single-quoted for the shell.
unexport TITLE BODY
MAKEOVERRIDES =
arg = '$(subst ','\'',$(value $(1)))'

##@ Setup

.PHONY: bootstrap
bootstrap: ## Install pinned tools and git hooks (idempotent)
	mise install
	lefthook install

##@ Quality

.PHONY: check-fast
check-fast: lint-scripts test-scripts forbidden-terms docs-check spec-check ## Fast checks to run after every change (target: under 60 s)

.PHONY: check
check: check-fast ## Full local gate to run before opening a PR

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
