import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from legajo.connector_sdk.contract import Outcome, Request
from legajo.connector_sdk.memory_sink import MemorySink
from legajo.connectors.ar_arca_ci.connector import SERVICE, ArcaConstancia
from legajo.connectors.ar_arca_ci.credentials import Credentials, generate_development
from legajo.connectors.ar_arca_ci.soap import SoapFault
from legajo.connectors.ar_arca_ci.wsaa import WsaaClient


def test_ticket_is_issued_once_and_cached(sim: TestClient, credentials: Credentials) -> None:
    client = WsaaClient(sim, "/arca/wsaa", credentials)
    first = client.ticket("ws_sr_constancia_inscripcion")
    assert first.token
    assert client.ticket("ws_sr_constancia_inscripcion") is first


def test_untrusted_certificate_is_refused(sim: TestClient, tmp_path: Path) -> None:
    stranger = generate_development(tmp_path)
    client = WsaaClient(sim, "/arca/wsaa", stranger)
    with pytest.raises(SoapFault, match="untrusted"):
        client.ticket("ws_sr_constancia_inscripcion")


def test_constancia_rejects_a_forged_sign(sim: TestClient, credentials: Credentials) -> None:
    wsaa = WsaaClient(sim, "/arca/wsaa", credentials)
    ticket = wsaa.ticket(SERVICE)
    wsaa._tickets[SERVICE] = dataclasses.replace(ticket, sign="forged")  # pyright: ignore[reportPrivateUsage]
    arca = ArcaConstancia(sim, "/arca/constancia", wsaa, "30799900013")
    request = Request(
        "entity.tax_status", [("ar.cuit", "30799900013")], "t", datetime.now(UTC) + timedelta(seconds=5), "k"
    )

    assert arca.fetch(request, MemorySink("test")).outcome is Outcome.UNAVAILABLE
    assert arca.fetch(request, MemorySink("test")).outcome is Outcome.OK
