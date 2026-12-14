---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0016 OpenSpec for behaviour specs, MADR for decisions

## Context and problem

The core assets of this system are behaviours: check outcome rules, state transitions, connector
semantics. They change through many small edits made mostly by coding agents, and reviewers need a
durable record of intended behaviour that is separate from why the system is built a certain way.

## Considered options

- GitHub Spec Kit.
- OpenSpec.
- A home-grown `docs/specs/` convention.
- ADRs only.

## Decision outcome

Chosen option: OpenSpec 2.4.1, pinned in `mise.toml`, with project-scoped skills for Claude Code and
Codex committed to the repository. Living specs in `openspec/specs/<capability>/` say what the system
does; changes in `openspec/changes/<name>/` carry the proposal, spec deltas and `tasks.md`. ADRs in
`docs/adr/` (MADR 4 with front matter) say why. OpenSpec is used only for behaviour changes; chores,
docs and refactors go straight to a PR. The PR gate enforces it: behaviour changes need a change that
passes `openspec validate --all --strict`, with every task checked and the change archived in the
same PR, or an explicit `No-Spec: <reason>`.

### Consequences

- Behaviour is reviewable as Markdown deltas, and agents get a task list per change.
- The OpenSpec CLI moves fast (2.0 broke compatibility a month before this decision); upgrades are
  chores that update this ADR.
- If the CLI ever gets in the way, the folders still work as a manual convention.

## Revisit when

- An OpenSpec upgrade breaks the committed specs or skills.

## Links

- [README.md](README.md)
