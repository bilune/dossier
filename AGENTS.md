# AGENTS.md

Guide for anyone (person or coding agent) working in this repository.

## What this is

`legajo` is a KYB verification platform prototype: Argentina first, other countries added as
country packs. Every external integration runs against local simulators; nothing calls real services.

## Layout

| Path | Contents |
|---|---|
| `docs/` | Architecture, ADRs, glossary, roadmap, runbooks; start at `docs/README.md` |
| `scripts/` | Workflow and check scripts called by `make` and the git hooks |
| `.github/` | Pull request template (no CI workflows: every gate runs locally) |

## Setup

```sh
brew bundle        # mise and libpq
make bootstrap     # pinned tools from mise.toml, git hooks from lefthook.yml
```

## Commands

| Command | What it does |
|---|---|
| `make help` | Lists every target |
| `make check-fast` | Fast checks; run after every change |
| `make check` | Full local gate; run before opening a PR |
| `make ci` | `make check` plus history-wide scans on a clean tree; records the commit it passed on |
| `make docs-check` | Markdown lint, relative links, ADR records and index, AGENTS.md commands and layout |
| `make adr-new TITLE=...` | Creates the next ADR from the template |
| `make adr-index` | Regenerates `docs/adr/index.md` |
| `make review` | Codex review of the branch, posted on its PR |
| `make pr TITLE=... BODY=...` | Opens a PR once the gates pass |
| `make merge` | Re-checks every gate and rebase-merges the branch's PR |
| `make sync-tasks` | Mirrors OpenSpec `tasks.md` checklists into linked issues |

## How to make a change

1. Branch from `main` as `<type>/<short-scope>` (for example `feat/arca-connector`).
2. Behaviour changes start with an OpenSpec change under `openspec/changes/<name>/` (proposal,
   spec deltas, `tasks.md`) before code. Chores, docs and refactors without behaviour change skip it.
3. Implement in small Conventional Commits; `make check-fast` after each change.
4. Check off `tasks.md` and archive the change in the same branch.
5. `make ci`, then `make pr TITLE="type(scope): subject" BODY=tmp/pr-body.md` with the body written
   from `.github/pull_request_template.md`.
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
