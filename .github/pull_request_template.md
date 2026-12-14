## Summary

<!-- One to three lines: what changes. -->

## Why

<!-- The problem or roadmap item this addresses. -->

Closes #
<!-- Or: No-Issue: <reason> -->

## Spec change

Spec change: <!-- openspec change name, archived in this PR before merge -->
<!-- Or, for chores, docs and refactors without behaviour change: No-Spec: <reason> -->

## Decisions

<!-- ADRs added or affected (docs/adr/NNNN-*.md), or "none". -->

## How verified

<!-- Exact commands and their results. -->

- `make ci`:
-

## Checklist

- [ ] `make ci` passed on the PR head
- [ ] Tests cover the new behaviour
- [ ] OpenSpec change validated with `--strict`, every task checked, archived in this PR
- [ ] ADR added for any cross-cutting decision
- [ ] AGENTS.md and runbooks updated if commands, layout or conventions changed
- [ ] Contracts and generated code in sync
- [ ] Only synthetic data; no secrets
- [ ] Codex review done (`make review`, at most two rounds) and every finding fixed or answered in one line
