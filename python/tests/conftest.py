from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from legajo.connectors.ar_arca_ci.connector import ArcaConstancia
from legajo.connectors.ar_arca_ci.credentials import Credentials, generate_development
from legajo.connectors.ar_arca_ci.wsaa import WsaaClient
from legajo.sim.app import create_app
from legajo.sim.wsaa import fingerprint


@pytest.fixture(scope="session")
def credentials(tmp_path_factory: pytest.TempPathFactory) -> Credentials:
    return generate_development(Path(tmp_path_factory.mktemp("arca")))


@pytest.fixture
def sim(credentials: Credentials) -> Iterator[TestClient]:
    with TestClient(create_app({fingerprint(credentials.certificate)})) as client:
        yield client


@pytest.fixture
def arca(sim: TestClient, credentials: Credentials) -> ArcaConstancia:
    wsaa = WsaaClient(sim, "/arca/wsaa", credentials)
    return ArcaConstancia(sim, "/arca/constancia", wsaa, "30799900013")
