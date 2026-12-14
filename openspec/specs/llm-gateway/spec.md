# llm-gateway Specification

## Purpose

Which LLM providers exist and how their answers stay reproducible.

## Requirements

### Requirement: Only fake and replay providers

The LLM gateway SHALL offer a fake provider, answering each task with a deterministic function of the
prompt, and a replay provider, answering from recordings keyed by the request hash. No provider calls
a network service.

#### Scenario: Missing recording

- **WHEN** the replay provider gets a prompt with no recording
- **THEN** it raises `MissingRecording` instead of answering

### Requirement: Stable request hash

The request hash SHALL be the SHA-256 of the canonical JSON of task, prompt version, input and output
schema, independent of key order.

#### Scenario: Reordered input

- **WHEN** two prompts differ only in the order of input keys
- **THEN** their request hashes are equal

### Requirement: Recording for replay

The LLM gateway SHALL offer a recording provider that answers through another provider and writes
each completion where the replay provider looks it up, so that replaying the same prompts gives the
same outputs.

#### Scenario: Record then replay

- **WHEN** prompts are answered through the recording provider and then sent to the replay provider
- **THEN** the replay provider returns the recorded outputs without raising `MissingRecording`
