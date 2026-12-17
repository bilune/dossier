import io
import zipfile
from datetime import date

import httpx
import pytest

from dossier.connector_sdk.mirror import Download
from dossier.connectors.ar_igj.feed import OFFICER, IgjFeed
from dossier.connectors.ar_igj.feed import MalformedDatasetError as IgjMalformed
from dossier.connectors.ar_rns.feed import MalformedDatasetError as RnsMalformed
from dossier.connectors.ar_rns.feed import RnsFeed
from dossier.sim.registries import RNS_COLUMNS, rns_csv

ENTITIES = "numero_correlativo,tipo_societario,razon_social,cuit\n"
AUTHORITIES = "numero_correlativo,apellido_nombre,tipo_administrador,tipo_documento,numero_documento\n"


def igj(entities: str, authorities: str) -> Download:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("entidades.csv", entities)
        archive.writestr("autoridades.csv", authorities)
    return Download(buffer.getvalue(), "download", "application/zip", date(2026, 12, 4))


def parse_igj(entities: str, authorities: str) -> list[object]:
    return list(IgjFeed(httpx.Client(), "").parse(igj(entities, authorities)))


@pytest.mark.parametrize(
    ("entities", "authorities"),
    [
        (ENTITIES + ",SA,X,30799900013\n", AUTHORITIES),
        (ENTITIES + "1,SA,X,30799900013\n", AUTHORITIES + ",A,PRESIDENTE,DNI,90000001\n"),
        (ENTITIES + "1,SA,X,30799900013\n2,SA,X,30-79990001-3\n", AUTHORITIES),
        (ENTITIES + "1,SA,X,30799900013\n1,SA,Y,30799900021\n", AUTHORITIES),
        (ENTITIES + "1,SA,X,30799900013\n", "numero_correlativo,apellido_nombre,tipo_administrador\n1,A,P\n"),
        (ENTITIES + "1,SA,X,30799900013\n", AUTHORITIES + "1,A,PRESIDENTE\n"),
    ],
    ids=[
        "entity-without-correlativo",
        "authority-without-correlativo",
        "repeated-cuit",
        "repeated-correlativo",
        "missing-document-columns",
        "short-row",
    ],
)
def test_ambiguous_or_incomplete_igj_archives_are_refused(entities: str, authorities: str) -> None:
    with pytest.raises(IgjMalformed):
        parse_igj(entities, authorities)


def test_repeated_appointments_make_one_reverse_record_per_company() -> None:
    records = parse_igj(
        ENTITIES + "1,SA,X,30799900013\n",
        AUTHORITIES
        + "1,A,PRESIDENTE,DNI,90000001\n1,A,PRESIDENTE,DNI,90000001\n1,A,DIRECTOR TITULAR,DNI,90000001\n",
    )
    reverse = [r for r in records if getattr(r, "kind", None) == OFFICER]
    assert len(reverse) == 1
    assert reverse[0].data["roles"] == ["DIRECTOR TITULAR", "PRESIDENTE"]  # type: ignore[attr-defined]


def test_a_truncated_rns_row_is_refused() -> None:
    truncated = rns_csv().rsplit(b",", len(RNS_COLUMNS) - 2)[0] + b"\n"
    with pytest.raises(RnsMalformed):
        list(
            RnsFeed(httpx.Client(), "").parse(Download(truncated, "download", "text/csv", date(2026, 11, 20)))
        )
