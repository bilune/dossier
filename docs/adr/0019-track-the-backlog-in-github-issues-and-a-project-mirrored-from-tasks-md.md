---
status: accepted
date: 2026-12-14
deciders: [maintainers]
supersedes: []
superseded-by: null
---

# 0019 Track the backlog in GitHub Issues and a Project, mirrored from tasks.md

## Context and problem

Several agents pick up work in parallel. They need one place to see what is ready, who holds it and
how far it is, without a second source of truth next to the OpenSpec `tasks.md` of each change.

## Considered options

- A backlog file in the repository.
- GitHub Issues grouped in a GitHub Project, with task progress mirrored from `tasks.md`.
- Issues with sub-issues per task.

## Decision outcome

Chosen option: GitHub Issues in the user-level Project "dossier". One issue per future OpenSpec change
or deliverable, with problem, scope, acceptance criteria, references and the expected change name.
Project fields: Status (Backlog, Ready, In progress, In review, Done), Phase (build order), Area and
Size. Labels carry the type, the area and `parallel-safe`.

`tasks.md` stays the source of truth. `scripts/sync_tasks.py` renders it one way into a managed block
of the issue named by the `Issue: #n` line of the proposal; `make pr`, `make merge` and
`make spec-archive` run it.

### Consequences

- Good: agents see ready work and progress in one board; the repository keeps the plan.
- Bad: the board needs GitHub; progress on the issue is only as fresh as the last sync.

## Revisit when

A change needs its tasks split across agents: then use sub-issues for that change.

## Links

- [AGENTS.md](../../AGENTS.md)
- [roadmap](../roadmap.md)
