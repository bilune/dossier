"""The demo builds its cases from the synthetic dataset and links each one to its trace."""

import json
from urllib.parse import parse_qs, urlparse

from legajo.demo.__main__ import load_case, trace_url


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
