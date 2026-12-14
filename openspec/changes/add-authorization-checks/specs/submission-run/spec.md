## ADDED Requirements

### Requirement: Person subjects

The planner SHALL resolve the subjects `applicant.dni`, `case.entity_name`, `case.people` and
`case.people_with_dni`, asking one task per identifier set, and SHALL merge the tasks of one
capability into one input whose outcome is the worst of theirs.

#### Scenario: Screening every person

- **WHEN** `watchlists` starts on a case with three people
- **THEN** it dispatches one PEP task per person and one sanctions task per person plus the company name
