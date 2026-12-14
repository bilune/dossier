---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0018 Local quality gates instead of hosted CI

## Context and problem

Every change must pass the same gate, mechanically, including late in long agent sessions when
discipline drifts. The repository is private and hosted CI is not used; GitHub hosts the repository,
pull requests and merges only.

## Considered options

- GitHub Actions workflows.
- Local gates: git hooks plus Make targets, with stamps that the PR and merge helpers verify.

## Decision outcome

Chosen option: local gates.

- lefthook runs formatters, linters, gitleaks and the forbidden-terms check on staged files, validates
  commit messages, and on pre-push runs `make check` and refuses pushes to `main`.
- `make ci` runs the full gate on a clean tree and stores the commit it passed on.
- `make pr` and `make merge` refuse to run unless that stamp matches the PR head, the branch contains
  `origin/main`, and the PR gate passes (title, forbidden terms, issue reference, OpenSpec change).
- `make review` runs a Codex review of the branch and posts it on the PR, at most twice per PR (the
  second round covers only the commits since the first); `make merge` requires a review of the head,
  or after two rounds of an ancestor of it, with every finding answered. Only correctness, contract,
  security and broken-check findings are fixed in the PR; the rest get a one-line reply.
- The repository allows rebase merges only, which keeps history linear.

Branch protection and rulesets are not available for this private repository on its current plan, so
the server does not enforce "PR required"; the hooks and helpers do.

### Consequences

- Fast feedback with no CI minutes or secrets in a hosted runner.
- A contributor who skips the hooks (`--no-verify`) can bypass the gate; the helpers are the backstop.

## Revisit when

- A second contributor joins, or the plan allows branch protection: enable a ruleset requiring PRs
  and linear history on `main`.

## Links

- [AGENTS.md](../../AGENTS.md)
