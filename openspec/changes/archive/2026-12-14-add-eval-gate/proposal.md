Issue: #20

# Proposal

## Why

Extraction quality changes are not measured.

## What Changes

- An eval runner (`make evals`) that extracts every legible synthetic document through the
  configured LLM provider (fake by default, replay when `DOSSIER_LLM_MODE=replay`) and scores each
  field against its label.
- Per-field metrics for each document type, list fields included (`holders.percentage`): accuracy,
  omission (a labelled value not grounded) and fabrication (a grounded value that differs from the
  label, or a value where the label has none, extra list items included).
- Thresholds in `evals/thresholds.json`: minimum accuracy and maximum omission rate per field, with
  per-field overrides, and fabrication capped at zero.
- `make evals` prints the per-field table, writes `evals/out/results.json`, and exits non-zero on
  any breach; `make check`, and so `make ci`, runs it.

## Capabilities

### New Capabilities

- `extraction-evals`: measuring extraction against labelled documents and gating changes on it.

## Impact

New `python/src/dossier/evals`, `evals/thresholds.json`, `Makefile`, `AGENTS.md`.
