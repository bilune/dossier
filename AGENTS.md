# AGENTS.md

Guide for anyone (person or coding agent) working in this repository.

## What this is

`dossier` is a KYB verification platform prototype: Argentina first, other countries added as
country packs. Every external integration runs against local simulators; nothing calls real services.

## Layout

| Path | Contents |
|---|---|
| `apps/web/` | Rails control plane; see `apps/web/AGENTS.md` |
| `python/` | Data plane: connectors, source simulator, worker, LLM gateway; see `python/AGENTS.md` |
| `contracts/` | OpenAPI document of the public API, JSON Schemas of internal payloads, shared examples, capability catalog (`capabilities.json`) |
| `country_packs/` | Versioned country packs per country (`ar/`): connector check definitions, policies, rule pack and RFI messages |
| `fixtures/synthetic/` | Generated synthetic documents, labels, scenarios and manifest (`make synth`) |
| `evals/` | Extraction eval thresholds (`thresholds.json`); results land in the ignored `evals/out/` |
| `infra/` | Postgres init scripts, evidence bucket setup, OpenTelemetry collector config, Grafana dashboards |
| `compose.yaml` | Local stack: Postgres 18, S3-compatible evidence store, collector, Grafana LGTM |
| `docs/` | Architecture, ADRs, glossary, roadmap, runbooks; start at `docs/README.md` |
| `openspec/` | Behaviour specs (`specs/`) and changes in flight or archived (`changes/`) |
| `.claude/` | Claude Code skills (OpenSpec workflow) |
| `.agents/` | Codex skills (OpenSpec workflow) |
| `scripts/` | Workflow and check scripts called by `make` and the git hooks |
| `.github/` | Pull request template (no CI workflows: every gate runs locally) |

## Setup

```sh
brew bundle        # mise and libpq
make bootstrap     # pinned tools, git hooks, Ruby gems, Python environment
make up            # local stack; Grafana on http://localhost:3001 (dashboards in the dossier folder)
```

Postgres listens on 5433 to avoid clashing with a local server; copy `.env.example` to `.env` to
change ports.

## Commands

| Command | What it does |
|---|---|
| `make help` | Lists every target |
| `make check-fast` | Fast checks; run after every change |
| `make check` | Full local gate, extraction evals included; run before opening a PR |
| `make evals` | Per-field extraction accuracy, omission and fabrication on the synthetic dataset; fails below `evals/thresholds.json` |
| `make ci` | `make check` plus history-wide scans on a clean tree; records the commit it passed on |
| `make up` / `make down` | Start or stop the local stack |
| `make test-ruby` | Rails specs (needs `make up`) |
| `make lint-ruby` | RuboCop, Brakeman, bundler-audit |
| `make lint-py` / `make test-py` | Ruff, pyright, import-linter / Python unit tests |
| `make test-py-integration` | Python tests against the local stack |
| `make contracts` / `make contracts-check` | Regenerate the Python models from `contracts/schemas` / fail when they are stale |
| `make sim` / `make worker` / `make docpipe` | Run the source simulator, connector worker, document pipeline |
| `make demo` | Four narrated cases end to end against the simulator, on its own database (needs `make up`) |
| `make synth` | Regenerate the synthetic documents, labels and scenarios in `fixtures/synthetic/` |
| `make mirrors` | Refresh the bulk-source mirrors now (`SOURCES="..."` for some); the worker also refreshes them on a schedule |
| `make docs-check` | Markdown lint, relative links, ADR records and index, AGENTS.md commands and layout |
| `make spec-check` | `openspec validate --all --strict` |
| `make spec-archive NAME=...` | Archives a finished OpenSpec change and syncs its issue |
| `make adr-new TITLE=...` | Creates the next ADR from the template |
| `make adr-index` | Regenerates `docs/adr/index.md` |
| `make review` | Codex review of the branch, posted on its PR |
| `make pr TITLE=... BODY=...` | Opens a PR once the gates pass |
| `make merge` | Re-checks every gate and rebase-merges the branch's PR |
| `make sync-tasks` | Mirrors OpenSpec `tasks.md` checklists into linked issues |

## Picking work

The backlog is the GitHub Project "dossier" (<https://github.com/users/bilune/projects/2>). Each issue
names its problem, scope, acceptance criteria, references and the expected OpenSpec change.

1. Take an issue with Status `Ready`, lowest Phase first. Issues labelled `parallel-safe` can run
   alongside others in the same Phase.
2. Assign yourself and set Status to `In progress`
   (`gh issue edit <n> --add-assignee @me`, then the Status field in the project).
3. Follow "How to make a change"; the PR moves the issue to `In review`, the merge closes it.

## How to make a change

1. Branch from `main` as `<type>/<short-scope>` (for example `feat/arca-connector`).
2. Behaviour changes start with an OpenSpec change under `openspec/changes/<name>/` (proposal,
   spec deltas, `tasks.md`) before code; the proposal's first line is `Issue: #<n>`. Chores, docs and
   refactors without behaviour change skip it.
3. Implement in small Conventional Commits; `make check-fast` after each change.
4. Check off `tasks.md`, then `make spec-archive NAME=<change>` in the same branch. The issue body
   mirrors `tasks.md` (`make sync-tasks`); edit the file, never the mirrored block. If a change ever
   needs its tasks split across agents, use sub-issues for it (ADR 0019).
5. `make ci`, then `make pr TITLE="type(scope): subject" BODY=tmp/pr-body.md` with the body written
   from `.github/pull_request_template.md`, including `Closes #<n>`.
6. `make review`, then triage each finding (rules below). Findings outside the diff get one PR comment
   containing `<!-- codex-response head=<sha> -->`.
7. `make merge`.

### Review rounds

- At most two Codex rounds per PR: the first covers the branch, the second (`make review` again) only
  the commits made since the first. `make review` refuses a third round.
- Fix in the PR only correctness bugs, contract or ADR violations, security or PII issues and broken
  checks. Reply to everything else in one line: declined, or deferred with an issue number.
- After the second round, `make merge` accepts its review on an ancestor of the head when the later
  commits only answer its findings, as long as every finding has a reply.
- Tooling problems found in review that the PR does not need go into their own small PR.

`main` only changes through merged PRs: the pre-push hook refuses direct pushes, and `make pr` and
`make merge` refuse to run unless `make ci` passed on the exact commit and the PR gate passes.

## What the gates enforce

- Commit messages and PR titles: Conventional Commits, header of at most 72 characters, imperative
  subject, scope from the list in `scripts/check_commit_msg.py`.
- No forbidden terms in files, commit messages, PR text or review comments
  (`scripts/check_forbidden_terms.py`; the list is stored as digests).
- No secrets (gitleaks on staged changes and on the whole history), no `.env` files, no blobs over
  5 MB outside `fixtures/`.
- PRs of type `feat` or `fix` reference an issue (`Closes #n`) or state `No-Issue: <reason>`.
- PRs of type `feat`, `fix` or `perf`, or touching behaviour code (`apps/web/app`, `apps/web/lib`,
  `apps/web/db/migrate`, `python/src`, `contracts`, `country_packs`), carry an OpenSpec change that
  passes `openspec validate --all --strict`, with every task checked and the change archived before
  merge, or state `No-Spec: <reason>`.
- Merge needs a Codex review of the PR head (or, after two rounds, of an ancestor) with every finding
  answered.

## Where decisions and knowledge live

- Why the system is built this way: ADRs in `docs/adr/` (index in `docs/adr/index.md`); write one with
  `docs/runbooks/new-adr.md`.
- The reference architecture: `docs/architecture/`. ADRs and specs win where they differ.
- Domain and internal vocabulary: `docs/glossary.md`.

## Code conventions

- Everything in English: code, comments, docs, commits.
- Small cohesive modules, precise names, consistent style, no dead code, no speculative abstractions.
- Comments only for what the code cannot say: why, invariants, non-obvious constraints. No comments
  that narrate the code, no section banners, no commented-out code.
- Docs are concise and use no em dashes.
- Only synthetic data. Secrets come from `.env`, never from committed files.
