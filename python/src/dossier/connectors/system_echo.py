"""Echo connector: returns its input as a fact. Proves the task pipeline end to end without a source."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from dossier.connector_sdk.contract import (
    Authority,
    Fact,
    Health,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
)


class SystemEcho:
    manifest = Manifest(
        name="system_echo",
        version="0.1.0",
        country="*",
        capabilities=frozenset({"system.echo"}),
        input_schemes=frozenset({"system.text"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.TENANT,
    )

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0]
        if scheme != "system.text":
            return Result(Outcome.INVALID_INPUT, error_detail="system.echo accepts system.text only")
        snapshot = raw_sink.put(json.dumps({"echo": value}).encode(), "echo", "application/json")
        return Result(
            Outcome.OK,
            facts=[Fact((scheme, value), "system.echo", value, snapshot.sha256)],
            snapshots=[snapshot],
        )

    def probe(self) -> Health:
        return Health(True, 0, "ok")

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        subject = ("system.text", "hello")
        request = Request(
            "system.echo", [subject], "golden", datetime.now(UTC) + timedelta(seconds=1), "golden"
        )
        return [(request, [Fact(subject, "system.echo", "hello", None)])]
