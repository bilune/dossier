# document-intake Specification

## Purpose

How uploads are validated and typed before extraction.

## Requirements

### Requirement: Instant validation

The document pipeline SHALL reject an upload that is not a PDF, exceeds 20 MB or 100 pages, is
encrypted, cannot be parsed or has a page that is neither a text layer of at least 40 characters nor
a scan of at least 150 dpi, with one error per problem whose message tells the uploader what to do.

#### Scenario: Unreadable scan

- **WHEN** a PDF whose only page is a 180-pixel-wide scan without text is validated
- **THEN** it is rejected with error `illegible` naming page 1, the resolution and the 150 dpi minimum

#### Scenario: Not a PDF

- **WHEN** an image or text file is validated
- **THEN** it is rejected with error `unsupported_type` asking for a PDF

### Requirement: Classification

An upload that passes instant validation SHALL be classified into a type from the Argentine
vocabulary with a confidence, through the LLM gateway; an answer outside the vocabulary or under
0.5 confidence SHALL give type `unknown` with warning `unclassified`, and a declared type that
differs from the classified one SHALL give warning `type_mismatch`.

#### Scenario: Synthetic documents

- **WHEN** each legible synthetic document is validated
- **THEN** it is accepted and classified as its labelled type, on the fake and on the replay provider

#### Scenario: Declared type differs

- **WHEN** an acta is uploaded declared as a poder
- **THEN** it is accepted with type `acta_designacion_autoridades` and warning `type_mismatch`
