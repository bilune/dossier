"""Checks every connector must pass, run by each connector's tests against the simulator."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from legajo.connector_sdk.contract import Connector, Fact, Outcome, Request
from legajo.connector_sdk.memory_sink import MemorySink


def request_for(connector: Connector, identifier: tuple[str, str]) -> Request:
    return Request(
        capability=next(iter(sorted(connector.manifest.capabilities))),
        identifiers=[identifier],
        tenant_id="contract-suite",
        deadline=datetime.now(UTC) + timedelta(seconds=5),
        idempotency_key="contract-suite",
    )


def check_golden_records(connector: Connector) -> None:
    records = connector.golden_records()
    assert records, f"{connector.manifest.name} declares no golden records"
    for request, expected in records:
        sink = MemorySink(connector.manifest.version)
        result = connector.fetch(request, sink)
        assert result.outcome is Outcome.OK, (request.identifiers, result)
        assert {_semantic(f) for f in expected} <= {_semantic(f) for f in result.facts}
        check_provenance(result.facts, sink)


def _semantic(fact: Fact) -> tuple[tuple[str, str], str, str, str]:
    """A fact without its provenance: subject, field, value and country extensions."""
    return fact.subject, fact.field, repr(fact.value), repr(sorted(fact.country_ext.items()))


def check_provenance(facts: Sequence[Fact], sink: MemorySink) -> None:
    for fact in facts:
        assert fact.snapshot_sha256 in sink.payloads, f"fact {fact.field} has no stored snapshot"


def check_outcome(connector: Connector, identifier: tuple[str, str], expected: Outcome) -> None:
    sink = MemorySink(connector.manifest.version)
    result = connector.fetch(request_for(connector, identifier), sink)
    assert result.outcome is expected, result
    if expected is not Outcome.OK:
        assert not result.facts
    if result.error_detail:
        assert identifier[1] not in result.error_detail, "error detail must not carry the identifier"
