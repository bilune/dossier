## ADDED Requirements

### Requirement: Recording for replay

The LLM gateway SHALL offer a recording provider that answers through another provider and writes
each completion where the replay provider looks it up, so that replaying the same prompts gives the
same outputs.

#### Scenario: Record then replay

- **WHEN** prompts are answered through the recording provider and then sent to the replay provider
- **THEN** the replay provider returns the recorded outputs without raising `MissingRecording`
