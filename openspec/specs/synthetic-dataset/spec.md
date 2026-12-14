# synthetic-dataset Specification

## Purpose

The synthetic documents, labels and scenarios used to develop and evaluate against.

## Requirements

### Requirement: Deterministic generation

`make synth` SHALL write every synthetic document, label and the manifest from committed inputs only,
so that two runs produce byte-identical files and an identical manifest.

#### Scenario: Two runs

- **WHEN** `make synth` runs twice
- **THEN** both runs write the same manifest, whose SHA-256 entries match the committed fixtures

### Requirement: Synthetic identifiers

Every CUIT and CUIL in the dataset SHALL pass the mod-11 check digit and sit in the synthetic ranges:
company CUIT bodies 30-7999xxxx and people DNIs 90.000.0xx.

#### Scenario: Identifier audit

- **WHEN** the labels of every document are scanned for identifiers
- **THEN** each CUIT and CUIL is valid and each DNI and CUIT is inside its synthetic range

### Requirement: DNI barcode

Each DNI document SHALL carry a PDF417 barcode, in the layout of the Argentine DNI front, whose
decoded fields equal the document's label values.

#### Scenario: Decoding the barcode

- **WHEN** the PDF417 image of a DNI document is decoded
- **THEN** procedure number, names, sex, DNI, copy, birth date and issue date equal the label

### Requirement: Scenarios

`scenarios.yaml` SHALL name each synthetic case with its company, applicant DNI, documents,
simulator failures to inject and expected findings, and generation SHALL fail when a scenario cites
a document that is not generated.

#### Scenario: Unknown document

- **WHEN** a scenario lists a document id the generator does not produce
- **THEN** generation stops with an error naming the scenario and the document
