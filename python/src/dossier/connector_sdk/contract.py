"""The connector contract (docs/architecture/c4.md §6.4). Connectors are pure adapters: retries,
caching and circuit breaking belong to the framework that wraps them."""

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Protocol


class Outcome(StrEnum):
    OK = "ok"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"
    RATE_LIMITED = "rate_limited"
    INVALID_INPUT = "invalid_input"
    PARSE_ERROR = "parse_error"


RETRYABLE = frozenset({Outcome.UNAVAILABLE, Outcome.RATE_LIMITED})


class Authority(StrEnum):
    AUTHORITATIVE = "authoritative"
    CORROBORATING = "corroborating"


class ResultScope(StrEnum):
    PUBLIC = "public"
    TENANT = "tenant"


@dataclass(frozen=True)
class Limits:
    """What the resilience guard enforces for a connector. Defaults are conservative until a source
    publishes quotas (c4.md §6.2)."""

    rate_per_sec: float = 10.0
    tenant_rate_per_sec: float = 5.0
    max_concurrency: int = 8
    max_attempts: int = 3
    breaker_failures: int = 5
    breaker_open_for: timedelta = timedelta(seconds=30)

    def __post_init__(self) -> None:
        if self.rate_per_sec <= 0 or self.tenant_rate_per_sec <= 0:
            raise ValueError("token rates must be positive")


@dataclass(frozen=True)
class Manifest:
    name: str
    version: str
    country: str
    capabilities: frozenset[str]
    input_schemes: frozenset[str]
    authority: Authority
    result_scope: ResultScope
    # Maximum age of a reusable answer per use (decision, prefill, monitoring); no entry, no reuse.
    freshness: Mapping[str, timedelta] = dataclasses.field(default_factory=dict[str, timedelta])
    batch_size: int = 1
    limits: Limits = Limits()


@dataclass(frozen=True)
class Request:
    capability: str
    identifiers: Sequence[tuple[str, str]]
    tenant_id: str
    deadline: datetime
    idempotency_key: str
    trace_context: Mapping[str, str] = dataclasses.field(default_factory=dict[str, str])


@dataclass(frozen=True)
class Snapshot:
    sha256: str
    operation: str
    content_type: str
    fetched_at: datetime
    connector_version: str
    blob_key: str


@dataclass(frozen=True)
class Fact:
    subject: tuple[str, str]
    field: str
    value: Any
    snapshot_sha256: str | None
    country_ext: Mapping[str, Any] = dataclasses.field(default_factory=dict[str, Any])
    confidence: float = 1.0


@dataclass(frozen=True)
class Result:
    outcome: Outcome
    facts: Sequence[Fact] = ()
    snapshots: Sequence[Snapshot] = ()
    error_detail: str | None = None


@dataclass(frozen=True)
class Health:
    healthy: bool
    latency_ms: int
    detail: str


class EvidenceUnavailableError(Exception):
    """The raw sink could not store a snapshot; no fact may be published without one."""


class RawSink(Protocol):
    def put(self, payload: bytes, operation: str, content_type: str) -> Snapshot: ...


class Connector(Protocol):
    manifest: Manifest

    def fetch(self, req: Request, raw_sink: RawSink) -> Result: ...

    def probe(self) -> Health: ...

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]: ...
