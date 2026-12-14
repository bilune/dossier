# document-extraction Specification

## Purpose

How document fields are read, grounded in their source text and validated.

## Requirements

### Requirement: Grounded fields

Every extracted value SHALL carry the page and character span of a verbatim quote found on that
page, and SHALL be kept only when the value is derivable from the quote; any other value SHALL be
returned as `rejected` with a reason and a null value.

#### Scenario: Synthetic documents

- **WHEN** each constancia, DNI, estatuto and acta of the synthetic dataset is extracted
- **THEN** every non-null field has a span on its page and equals the label

#### Scenario: Fabricated value

- **WHEN** the model answers a value its quote does not support, or a quote absent from the page
- **THEN** the field is `rejected` with reason `not_in_quote` or `quote_not_found` and value null

### Requirement: Argentine validators

Extraction SHALL reject a CUIT or CUIL with a wrong mod-11 check digit and SHALL report findings for
a mandate that does not start before it ends, a capital that differs from shares times par value,
and a DNI whose PDF417 barcode is unreadable or disagrees with the extracted text.

#### Scenario: Wrong check digit

- **WHEN** the model answers a CUIT whose check digit is wrong
- **THEN** the field is `rejected` with reason `invalid_check_digit`

#### Scenario: Barcode disagrees

- **WHEN** a DNI's text and its barcode differ on a field
- **THEN** the extraction reports finding `barcode_mismatch` naming that field
