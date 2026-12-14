# Tasks

## 1. Eval gate

- [ ] 1.1 Scorer: per-field accuracy, omission and fabrication, list items aligned by position
- [ ] 1.2 Runner over the synthetic dataset with the configured provider, table and `evals/out`
- [ ] 1.3 `evals/thresholds.json` and the breach check
- [ ] 1.4 `make evals`, wired into `make check`; AGENTS.md
- [ ] 1.5 Tests: perfect run passes, fabrication and omission counted, breach fails
