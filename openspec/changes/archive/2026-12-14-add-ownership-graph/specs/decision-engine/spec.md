## ADDED Requirements

### Requirement: Rules over derived signals

A derived check's rules SHALL match on its captured signals: `is` compares a signal with a value,
and a bare `signal` holds when the signal is present and not empty or false. An RFI message MAY name
the document type its item requests.

#### Scenario: Ownership gap requests the register

- **WHEN** `ownership` warns with `bo_declaration_mismatch`
- **THEN** the RFI item `rfi.bo_declaration_mismatch` requests `registro_acciones`
