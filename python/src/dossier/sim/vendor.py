"""Simulated PEP and adverse media screening vendor: a JSON search API behind an API key, scoring
synthetic entries by name and returning every candidate above its own low floor. Narrowing down to
real hits is the client's job, as with real vendors."""

import uuid
from dataclasses import asdict, dataclass
from typing import Any

from fastapi import APIRouter, Header, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from dossier.common.names import score
from dossier.sim.control import Control

API_KEY = "dossier-dev-only"
CANDIDATE_FLOOR = 0.6
PEP = "pep"
ADVERSE_MEDIA = "adverse_media"


@dataclass(frozen=True)
class Profile:
    id: str
    dataset: str
    name: str
    dni: str | None
    birth_year: int | None
    details: dict[str, Any]


PROFILES = (
    Profile(
        "P-1001",
        PEP,
        "María Laura Benítez",
        "90001011",
        1968,
        {
            "category": "senior_official",
            "position": "Secretaria de Estado",
            "since": "2019-12-10",
            "until": "2023-12-10",
        },
    ),
    Profile(
        "P-1002",
        PEP,
        "Carlos Alberto Ferreyra",
        "90001022",
        1961,
        {"category": "legislator", "position": "Diputado nacional", "since": "2021-12-10", "until": None},
    ),
    Profile(
        "P-1003",
        PEP,
        "Julián Ferreyra Ocampo",
        "90001033",
        1990,
        {"category": "family_member", "position": "Hijo de P-1002", "since": "2021-12-10", "until": None},
    ),
    Profile(
        "M-2001",
        ADVERSE_MEDIA,
        "Ramón Esteban Acosta",
        None,
        1975,
        {
            "headline": "Investigan a un empresario por lavado de activos",
            "outlet": "Noticiero Sintético",
            "published": "2026-08-14",
            "topics": ["money_laundering"],
        },
    ),
    Profile(
        "M-2002",
        ADVERSE_MEDIA,
        "Ramón E. Acosta",
        None,
        None,
        {
            "headline": "Procesan a directivos de una distribuidora por estafa",
            "outlet": "Crónica de Prueba",
            "published": "2026-10-02",
            "topics": ["fraud"],
        },
    ),
)


class Search(BaseModel):
    name: str = Field(min_length=1)
    dni: str | None = None
    birth_year: int | None = None
    datasets: list[str] = Field(min_length=1)


def router(control: Control) -> APIRouter:
    api = APIRouter()

    @api.post("/vendor/v2/search")
    def search(body: Search, x_api_key: str | None = Header(default=None)) -> Response:
        if failure := control.http_response("vendor"):
            return failure
        if x_api_key != API_KEY:
            return JSONResponse({"error": "invalid_api_key"}, status_code=401)
        if unknown := set(body.datasets) - {PEP, ADVERSE_MEDIA}:
            return JSONResponse({"error": f"unknown datasets {sorted(unknown)}"}, status_code=422)
        candidates = [
            {**asdict(p), "score": s}
            for p in PROFILES
            if p.dataset in body.datasets and (s := score(body.name, p.name)) >= CANDIDATE_FLOOR
        ]
        candidates.sort(key=lambda c: -c["score"])
        return JSONResponse({"search_id": str(uuid.uuid4()), "candidates": candidates})

    return api
