## MODIFIED Requirements

### Requirement: Failure injection

`POST /_control/inject` SHALL make calls to a service fail as unavailable, rate limited, with a SOAP
fault or with a malformed body, for the next `count` calls, for `seconds` seconds, or until cleared
when neither is given. `POST /_control/clear` SHALL clear one service's injection and
`POST /_control/reset` every injection.

#### Scenario: One injected failure

- **WHEN** one `unavailable` failure is injected for `constancia`
- **THEN** the next call answers 503 and the following one succeeds

#### Scenario: Outage that recovers

- **WHEN** an `unavailable` failure is injected for `constancia` for 60 seconds
- **THEN** every call in those 60 seconds answers 503 and calls after them succeed

#### Scenario: Open-ended outage

- **WHEN** a failure is injected without `count` or `seconds`
- **THEN** calls fail until `POST /_control/clear` names the service
