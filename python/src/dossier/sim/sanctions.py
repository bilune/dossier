"""Simulated sanctions lists with synthetic designations: the UN consolidated list (XML), the OFAC
SDN list (sdn.csv) and RePET (an HTML listing; it has no export)."""

import csv
import io
from dataclasses import dataclass

from fastapi import APIRouter, Response

from dossier.sim.control import Control

UN_GENERATED = "2026-12-10T09:00:00.000Z"
REPET_UPDATED = "09/12/2026"


@dataclass(frozen=True)
class Designation:
    id: str
    kind: str  # individual or entity
    names: tuple[str, ...]  # primary name first, then aliases
    program: str
    listed_on: str


UN = (
    Designation(
        "6900001", "individual", ("RAMIRO ESTEBAN QUINTANA VELEZ", "RAMIRO QUINTANA"), "QDi.901", "2019-05-14"
    ),
    Designation("6900002", "individual", ("OMAR FARID SALEM",), "QDi.902", "2021-02-03"),
    Designation("6900101", "entity", ("FRENTE DEL ALBA RESISTENTE", "FAR"), "QDe.950", "2018-11-30"),
)
OFAC = (
    Designation("39001", "individual", ("SOSA, Hector Danilo", "EL TANO"), "SDNTK", "2024-06-18"),
    Designation("39002", "individual", ("MARQUEZ ORTEGA, Celia",), "SDNTK", "2023-01-09"),
    Designation("39003", "entity", ("NAVIERA COSTA NEGRA S.A.",), "SDGT", "2022-08-22"),
)
REPET = (
    Designation(
        "R-0041", "individual", ("VILLEGAS, Bruno Matías", "EL RUSO"), "Designación nacional", "12/03/2025"
    ),
    Designation("R-0042", "entity", ("FRENTE ARMADO DEL NORTE",), "Designación nacional", "12/03/2025"),
    Designation(
        "R-0001", "individual", ("QUINTANA VELEZ, Ramiro Esteban",), "Consejo de Seguridad ONU", "14/05/2019"
    ),
)


def router(control: Control) -> APIRouter:
    api = APIRouter()

    @api.get("/un/consolidated.xml")
    def un() -> Response:
        if failure := control.http_response("un"):
            return failure
        return Response(_un_xml(), media_type="application/xml")

    @api.get("/ofac/sdn.csv")
    def ofac() -> Response:
        if failure := control.http_response("ofac"):
            return failure
        return Response(_ofac_csv(), media_type="text/csv")

    @api.get("/repet/listado")
    def repet() -> Response:
        if failure := control.http_response("repet"):
            return failure
        return Response(_repet_html(), media_type="text/html; charset=utf-8")

    return api


def _un_xml() -> bytes:
    individuals: list[str] = []
    entities: list[str] = []
    for d in UN:
        aliases = "".join(f"<ALIAS_NAME>{alias}</ALIAS_NAME>" for alias in d.names[1:])
        if d.kind == "individual":
            parts = "".join(
                f"<{tag}>{word}</{tag}>"
                for tag, word in zip(
                    ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME"),
                    d.names[0].split(),
                    strict=False,
                )
            )
            individuals.append(
                f"<INDIVIDUAL><DATAID>{d.id}</DATAID>{parts}"
                f"<REFERENCE_NUMBER>{d.program}</REFERENCE_NUMBER><LISTED_ON>{d.listed_on}</LISTED_ON>"
                f"<INDIVIDUAL_ALIAS>{aliases}</INDIVIDUAL_ALIAS></INDIVIDUAL>"
            )
        else:
            entities.append(
                f"<ENTITY><DATAID>{d.id}</DATAID><FIRST_NAME>{d.names[0]}</FIRST_NAME>"
                f"<REFERENCE_NUMBER>{d.program}</REFERENCE_NUMBER><LISTED_ON>{d.listed_on}</LISTED_ON>"
                f"<ENTITY_ALIAS>{aliases}</ENTITY_ALIAS></ENTITY>"
            )
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><CONSOLIDATED_LIST dateGenerated="{UN_GENERATED}">'
        f"<INDIVIDUALS>{''.join(individuals)}</INDIVIDUALS><ENTITIES>{''.join(entities)}</ENTITIES>"
        "</CONSOLIDATED_LIST>"
    ).encode()


def _ofac_csv() -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    for d in OFAC:
        aliases = "; ".join(f"a.k.a. '{alias}'" for alias in d.names[1:])
        sdn_type = "individual" if d.kind == "individual" else "-0- "
        writer.writerow(
            [d.id, d.names[0], sdn_type, d.program, *(["-0- "] * 7), f"{aliases}." if aliases else "-0- "]
        )
    return out.getvalue().encode()


def _repet_html() -> bytes:
    rows = "".join(
        f"<tr><td>{'Persona' if d.kind == 'individual' else 'Entidad'}</td><td>{d.id}</td>"
        f"<td>{d.names[0]}</td><td>{', '.join(d.names[1:])}</td>"
        f"<td>{d.program}</td><td>{d.listed_on}</td></tr>"
        for d in REPET
    )
    return (
        "<html><head><meta charset='utf-8'><title>RePET</title></head><body>"
        f"<p class='actualizacion'>Actualizado al {REPET_UPDATED}</p>"
        "<table id='repet'><thead><tr><th>Tipo</th><th>Identificador</th><th>Nombre</th><th>Alias</th>"
        "<th>Origen</th><th>Fecha de designación</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    ).encode()
