import dataclasses
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Fact, Outcome, RawSink, Request, Result
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connectors.ar_arca.credentials import Credentials
from dossier.connectors.ar_arca.soap import SoapError
from dossier.connectors.ar_arca.wsaa import WsaaClient
from dossier.connectors.ar_arca_ci.connector import ArcaConstancia
from dossier.connectors.system_echo import SystemEcho
from dossier.sim.app import create_app
from dossier.sim.wsaa import fingerprint

TICKET = (
    "&lt;loginTicketResponse&gt;&lt;header&gt;&lt;expirationTime&gt;2099-01-01T00:00:00+00:00"
    "&lt;/expirationTime&gt;&lt;/header&gt;&lt;credentials&gt;&lt;token&gt;t&lt;/token&gt;"
    "&lt;sign&gt;s&lt;/sign&gt;&lt;/credentials&gt;&lt;/loginTicketResponse&gt;"
)


def lookup(arca: ArcaConstancia, cuit: str, deadline: timedelta = timedelta(seconds=5)) -> Result:
    request = Request("entity.tax_status", [("ar.cuit", cuit)], "t", datetime.now(UTC) + deadline, "k")
    return arca.fetch(request, MemorySink("test"))


def test_hyphenated_cuit_is_normalized(arca: ArcaConstancia) -> None:
    result = lookup(arca, "30-79990001-3")
    assert result.outcome is Outcome.OK
    assert {f.subject for f in result.facts} == {("ar.cuit", "30799900013")}


def test_snapshot_hashes_the_bytes_received(arca: ArcaConstancia) -> None:
    sink = MemorySink("test")
    request = Request(
        "entity.tax_status", [("ar.cuit", "30799900013")], "t", datetime.now(UTC) + timedelta(seconds=5), "k"
    )
    result = arca.fetch(request, sink)
    assert sink.payloads[result.snapshots[0].sha256].startswith(b"<?xml")


def test_rate_limit_is_classified(arca: ArcaConstancia, sim: TestClient) -> None:
    lookup(arca, "30799900013")
    sim.post("/_control/inject", json={"service": "constancia", "failure": "rate_limited"})  # pyright: ignore[reportUnknownMemberType]
    assert lookup(arca, "30799900013").outcome is Outcome.RATE_LIMITED


def test_expired_deadline_skips_the_source(arca: ArcaConstancia) -> None:
    result = lookup(arca, "30799900013", deadline=timedelta(seconds=-1))
    assert result.outcome is Outcome.UNAVAILABLE
    assert result.error_detail == "deadline_exceeded"


def test_rejected_ticket_is_evicted(credentials: Credentials) -> None:
    trusted = {fingerprint(credentials.certificate)}
    with TestClient(create_app(trusted)) as first:
        wsaa = WsaaClient(first, "/arca/wsaa", credentials)
        assert (
            lookup(ArcaConstancia(first, "/arca/constancia", wsaa, "30799900013"), "30799900013").outcome
            is Outcome.OK
        )
    with TestClient(create_app(trusted)) as restarted:
        wsaa._http = restarted  # pyright: ignore[reportPrivateUsage]
        arca = ArcaConstancia(restarted, "/arca/constancia", wsaa, "30799900013")
        assert lookup(arca, "30799900013").outcome is Outcome.UNAVAILABLE
        assert lookup(arca, "30799900013").outcome is Outcome.OK


def test_response_for_another_taxpayer_is_a_parse_error(credentials: Credentials, tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/wsaa":
            return httpx.Response(200, text=envelope(f"<loginCmsReturn>{TICKET}</loginCmsReturn>"))
        other = "<datosGenerales><idPersona>30799900021</idPersona><razonSocial>X</razonSocial>"
        return httpx.Response(
            200, text=envelope(f"{other}<estadoClave>ACTIVO</estadoClave></datosGenerales>")
        )

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://source")
    arca = ArcaConstancia(http, "/constancia", WsaaClient(http, "/wsaa", credentials), "30799900013")
    assert lookup(arca, "30799900013").outcome is Outcome.PARSE_ERROR


def test_malformed_ticket_raises_a_soap_error(credentials: Credentials) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=envelope("<loginCmsReturn>&lt;not-xml</loginCmsReturn>"))

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://source")
    with pytest.raises(SoapError):
        WsaaClient(http, "/wsaa", credentials).ticket("ws_sr_constancia_inscripcion")


def test_contract_suite_rejects_facts_about_another_subject() -> None:
    class WrongSubject(SystemEcho):
        def fetch(self, req: Request, raw_sink: RawSink) -> Result:
            result = super().fetch(req, raw_sink)
            facts: Sequence[Fact] = [
                dataclasses.replace(f, subject=("system.text", "other")) for f in result.facts
            ]
            return dataclasses.replace(result, facts=facts)

    with pytest.raises(AssertionError):
        contract_suite.check_golden_records(WrongSubject())


def envelope(body: str) -> str:
    return f'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>{body}</soap:Body></soap:Envelope>'


def test_login_counts_against_the_deadline(credentials: Credentials) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        time.sleep(0.05)
        return httpx.Response(200, text=envelope(f"<loginCmsReturn>{TICKET}</loginCmsReturn>"))

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://source")
    arca = ArcaConstancia(http, "/constancia", WsaaClient(http, "/wsaa", credentials), "30799900013")
    result = lookup(arca, "30799900013", deadline=timedelta(milliseconds=20))
    assert (result.outcome, result.error_detail) == (Outcome.UNAVAILABLE, "deadline_exceeded")


def test_rate_limited_probe_is_unhealthy(arca: ArcaConstancia, sim: TestClient) -> None:
    sim.post("/_control/inject", json={"service": "constancia", "failure": "rate_limited"})  # pyright: ignore[reportUnknownMemberType]
    assert not arca.probe().healthy
