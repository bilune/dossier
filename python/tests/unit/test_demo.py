"""The demo builds its cases from the synthetic dataset and links each one to its trace."""

import json
import os
import signal
import subprocess
from urllib.parse import parse_qs, urlparse

import pytest

from dossier.demo.__main__ import environment, group_alive, load_case, stop, trace_url


def test_a_case_comes_from_the_manifest_and_the_document_labels() -> None:
    case = load_case("arca_outage_recovers")

    assert case.company == "30799900013"
    assert case.applicant == {"dni": "90000007", "name": "PABLO MARTIN ROLDAN"}
    assert case.owners == [
        {"name": "JUAN CARLOS PEREYRA", "dni": "90000001"},
        {"name": "MARIA LAURA GOMEZ", "dni": "90000002"},
    ]
    assert case.inject == [{"count": 3, "failure": "unavailable", "service": "constancia"}]
    assert "30799900013-acta" in case.documents


def test_the_trace_link_opens_the_trace_in_grafana_explore() -> None:
    url = urlparse(trace_url("0af7651916cd43dd8448eb211c80319c"))

    left = json.loads(parse_qs(url.query)["left"][0])
    assert (url.netloc, url.path) == ("localhost:3001", "/explore")
    assert left["queries"][0]["query"] == "0af7651916cd43dd8448eb211c80319c"
    assert left["queries"][0]["datasource"]["uid"] == "tempo"


def test_the_demo_database_cannot_be_redirected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARY_DATABASE_URL", "postgres://localhost/dossier_development")
    monkeypatch.setenv("DOSSIER_LLM_MODE", "replay")

    env = environment()

    assert "PRIMARY_DATABASE_URL" not in env
    assert env["DATABASE_URL"].endswith("/dossier_demo")
    assert env["DOSSIER_LLM_MODE"] == "fake"
    assert env["DOSSIER_REFERENCE_DATE"] == "2026-12-01"


def test_stopping_a_service_stops_what_outlived_its_wrapper() -> None:
    service = subprocess.Popen(
        ["/bin/sh", "-c", "sleep 60 & echo started; wait"], start_new_session=True, stdout=subprocess.PIPE
    )
    assert service.stdout
    assert service.stdout.readline() == b"started\n"
    os.kill(service.pid, signal.SIGKILL)
    service.wait()
    assert group_alive(service.pid)

    stop(service)

    assert not group_alive(service.pid)
