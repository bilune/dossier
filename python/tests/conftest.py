from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dossier.connector_sdk.contract_suite import Inject
from dossier.connectors.ar_arca.credentials import Credentials, generate_development
from dossier.connectors.ar_arca.wsaa import WsaaClient
from dossier.connectors.ar_arca_a13.connector import ArcaPadronA13
from dossier.connectors.ar_arca_ci.connector import ArcaConstancia
from dossier.connectors.ar_bcra_cdeu.connector import BcraCentralDeudores
from dossier.connectors.vnd_screening.connector import VendorScreening
from dossier.sim.app import create_app
from dossier.sim.wsaa import fingerprint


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


@pytest.fixture
def a13(sim: TestClient, credentials: Credentials) -> ArcaPadronA13:
    return ArcaPadronA13(sim, "/arca/a13", WsaaClient(sim, "/arca/wsaa", credentials), "30799900013")


@pytest.fixture
def injector(sim: TestClient) -> Callable[[str], Inject]:
    """Failure injection into one simulated service, in the shape the contract suite takes."""

    def for_service(service: str) -> Inject:
        def inject(failure: str | None, count: int | None) -> None:
            if failure is None:
                sim.post("/_control/clear", json={"service": service})  # pyright: ignore[reportUnknownMemberType]
            else:
                body = {"service": service, "failure": failure, "count": count}
                sim.post("/_control/inject", json=body)  # pyright: ignore[reportUnknownMemberType]

        return inject

    return for_service


@pytest.fixture
def bcra(sim: TestClient) -> BcraCentralDeudores:
    return BcraCentralDeudores(sim, "/bcra/CentralDeDeudores/v1.0", "30799900013")


@pytest.fixture
def vendor(sim: TestClient) -> VendorScreening:
    return VendorScreening(sim, "/vendor/v2", "dossier-dev-only")
