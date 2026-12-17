from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import cast

import httpx
import pytest
from fastapi.testclient import TestClient

from dossier.connector_sdk import contract_suite
from dossier.connector_sdk.contract import Fact, Outcome, Request, Result
from dossier.connector_sdk.contract_suite import Inject
from dossier.connector_sdk.memory_sink import MemorySink
from dossier.connectors.vnd_screening.connector import ADVERSE_MEDIA, PEP, VendorScreening


def ask(vendor: VendorScreening, capability: str, *identifiers: tuple[str, str]) -> Result:
    sink = MemorySink("test")
    request = Request(capability, list(identifiers), "t", datetime.now(UTC) + timedelta(seconds=5), "k")
    result = vendor.fetch(request, sink)
    contract_suite.check_provenance(result.facts, sink)
    return result


def values(facts: Sequence[Fact], field: str) -> list[object]:
    return [f.value for f in facts if f.field == field]


def test_vendor_passes_the_contract_suite(vendor: VendorScreening, injector: Callable[[str], Inject]) -> None:
    contract_suite.check_golden_records(vendor)
    contract_suite.check_guard(vendor, ("person.name", "Carlos Alberto Ferreyra"), injector("vendor"))
    assert vendor.probe().healthy


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        ("rate_limited", Outcome.RATE_LIMITED),
        ("unavailable", Outcome.UNAVAILABLE),
        ("malformed", Outcome.PARSE_ERROR),
    ],
)
def test_vendor_failures_are_classified(
    vendor: VendorScreening, injector: Callable[[str], Inject], failure: str, outcome: Outcome
) -> None:
    injector("vendor")(failure, None)
    contract_suite.check_outcome(vendor, ("person.name", "Carlos Alberto Ferreyra"), outcome)
    assert not vendor.probe().healthy


def test_a_seeded_pep_matches_with_category_and_score(vendor: VendorScreening) -> None:
    result = ask(vendor, PEP, ("person.name", "Maria Benitez"), ("person.birth_year", "1969"))
    (match,) = values(result.facts, "screening.pep_match")
    assert isinstance(match, dict)
    assert (match["vendor_id"], match["category"]) == ("P-1001", "senior_official")
    assert 0.85 <= match["score"] < 1


def test_a_near_miss_under_the_threshold_is_no_hit(vendor: VendorScreening, sim: TestClient) -> None:
    body = {"name": "Carla Ferreyra", "datasets": ["pep"]}
    response = httpx.Client.post(
        sim, "/vendor/v2/search", json=body, headers={"X-Api-Key": "dossier-dev-only"}
    )
    scores = [float(c["score"]) for c in cast("list[dict[str, float]]", response.json()["candidates"])]
    assert scores
    assert max(scores) < 0.85
    result = ask(vendor, PEP, ("person.name", "Carla Ferreyra"))
    assert values(result.facts, "screening.pep_hits") == [0]
    assert values(result.facts, "screening.pep_match") == []


@pytest.mark.parametrize(
    "refinement", [("ar.dni", "90009999"), ("person.birth_year", "1980")], ids=["other-dni", "other-year"]
)
def test_a_contradicting_dni_or_birth_year_rules_a_match_out(
    vendor: VendorScreening, refinement: tuple[str, str]
) -> None:
    result = ask(vendor, PEP, ("person.name", "Carlos Alberto Ferreyra"), refinement)
    assert values(result.facts, "screening.pep_hits") == [0]


def test_adverse_media_returns_each_article(vendor: VendorScreening) -> None:
    result = ask(vendor, ADVERSE_MEDIA, ("person.name", "Ramon Acosta"), ("person.birth_year", "1975"))
    articles = cast("list[dict[str, list[str]]]", values(result.facts, "screening.adverse_media_hit"))
    assert sorted(a["topics"][0] for a in articles) == ["fraud", "money_laundering"]
    assert all(f.country_ext == {} for f in result.facts)


def test_outages_and_rejected_keys_leave_screening_unverified(
    vendor: VendorScreening, sim: TestClient, injector: Callable[[str], Inject]
) -> None:
    injector("vendor")("unavailable", 1)
    assert ask(vendor, PEP, ("person.name", "Maria Benitez")).outcome is Outcome.UNAVAILABLE
    wrong_key = VendorScreening(sim, "/vendor/v2", "not-the-key")
    result = ask(wrong_key, PEP, ("person.name", "Maria Benitez"))
    assert (result.outcome, result.error_detail) == (Outcome.UNAVAILABLE, "HTTP 401")
    assert not wrong_key.probe().healthy


@pytest.mark.parametrize(
    "identifiers",
    [
        [("ar.dni", "90001022")],
        [("person.name", "  ")],
        [("person.name", "Maria Benitez"), ("ar.dni", "12a")],
        [("person.name", "Maria Benitez"), ("ar.cuit", "30799900013")],
        [("person.name", "---")],
        [("person.name", "C. A. F."), ("ar.dni", "90001022")],
        [("person.name", "Carlos Alberto Ferreyra"), ("ar.dni", "90001022"), ("ar.dni", "90009999")],
    ],
    ids=[
        "no-name",
        "blank-name",
        "bad-dni",
        "unknown-refinement",
        "punctuation-only",
        "initials-only",
        "two-dnis",
    ],
)
def test_identifiers_that_do_not_fit_are_invalid(
    vendor: VendorScreening, identifiers: list[tuple[str, str]]
) -> None:
    assert ask(vendor, PEP, *identifiers).outcome is Outcome.INVALID_INPUT


@pytest.mark.parametrize("bad", ['"NaN"', "1e400", "1.5", "-0.1", '"high"'])
def test_unusable_vendor_scores_are_unreadable(bad: str) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        details = '{"category": "legislator"}'
        candidate = (
            f'{{"id": "X", "dataset": "pep", "name": "Maria Benitez", "score": {bad}, "details": {details}}}'
        )
        return httpx.Response(200, content=f'{{"candidates": [{candidate}]}}'.encode())

    with httpx.Client(transport=httpx.MockTransport(answer), base_url="http://vendor") as http:
        result = ask(VendorScreening(http, "http://vendor", "key"), PEP, ("person.name", "Maria Benitez"))
    assert (result.outcome, len(result.snapshots)) == (Outcome.PARSE_ERROR, 1)
