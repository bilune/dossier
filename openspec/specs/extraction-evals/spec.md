# extraction-evals Specification

## Purpose

How extraction quality is measured against labelled documents and how changes are gated on it.

## Requirements

### Requirement: Per-field metrics

The eval runner SHALL extract every legible labelled document of the synthetic dataset and report,
per document type and field (list fields included), the accuracy, omission rate and fabrication
count against the labels.

#### Scenario: Table

- **WHEN** `make evals` runs
- **THEN** it prints one row per document type and field with its accuracy, omissions and
  fabrications

#### Scenario: Fabrication counted

- **WHEN** the provider answers a grounded value that differs from the label
- **THEN** the field's fabrication count includes it

### Requirement: Threshold gate

The eval runner SHALL fail when any field's accuracy is below its minimum, its omission rate is
above its maximum, or it has any fabrication, and the full local gate SHALL run it.

#### Scenario: Breach

- **WHEN** a change makes a field fall below its threshold
- **THEN** `make evals` exits non-zero naming the field, and `make ci` fails
