Issue: #17

# Proposal

## Why

There are no realistic documents or source records to develop and evaluate the document pipeline
against.

## What Changes

- A `dossier.synth` package and `make synth`, writing `fixtures/synthetic/`: one PDF per document,
  one JSON label per document, and `manifest.json` with the SHA-256 of every file and the scenarios.
- Documents: constancia de inscripción, estatuto, acta de designación de autoridades, registro de
  acciones, poder and DNI front (with a PDF417 barcode carrying the label values), plus one
  low-resolution scan without a text layer, for five synthetic companies (SA, SRL, SAS) and their
  officers, shareholders and attorneys. Text layers vary between two wordings per type.
- Companies, people, status and registry data come from the simulator's dataset, so documents agree
  with what the simulated sources answer; the generator adds only what documents carry (capital,
  shareholdings, officers and mandates, powers).
- `scenarios.yaml` names synthetic cases (company, applicant, documents, simulator failures to
  inject, expected findings such as an expired mandate or poder or a shareholding gap).
- Output is byte-for-byte deterministic; a unit test regenerates it and compares the manifest with
  the committed one.

## Capabilities

### New Capabilities

- `synthetic-dataset`: deterministic synthetic documents, labels and scenarios.

## Impact

`python/src/dossier/synth`, `fixtures/synthetic`, `Makefile`, Python dependencies (fpdf2, pypdf,
zxing-cpp, Pillow, PyYAML), import-linter contracts.
