from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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
