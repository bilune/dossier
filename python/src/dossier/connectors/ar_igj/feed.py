import csv
import io
import zipfile
from collections import defaultdict
from collections.abc import Iterator

import httpx

from dossier.common.cuit import normalize
from dossier.connector_sdk.mirror import Download, Record
from dossier.connectors.ckan import latest_resource

SOURCE = "ar_igj"
VERSION = "0.1.0"
PACKAGE = "entidades-constituidas-en-la-inspeccion-general-de-justicia-igj"
ENTITY = "entity"
OFFICER = "officer"


class MalformedDatasetError(Exception):
    pass


class IgjFeed:
    source = SOURCE
    version = VERSION

    def __init__(self, http: httpx.Client, portal: str) -> None:
        self._http, self._portal = http, portal

    def download(self) -> Download:
        return latest_resource(self._http, self._portal, PACKAGE, "ZIP", "application/zip")

    def parse(self, download: Download) -> Iterator[Record]:
        """One record per entity, keyed by CUIT, listing its authorities; one per DNI and company,
        with that person's roles there, for the reverse search. Entities without a CUIT cannot be looked
        up and are skipped."""
        try:
            with zipfile.ZipFile(io.BytesIO(download.payload)) as archive:
                entities = _rows(archive, "entidades.csv", {"numero_correlativo", "razon_social", "cuit"})
                authorities = _rows(
                    archive,
                    "autoridades.csv",
                    {
                        "numero_correlativo",
                        "apellido_nombre",
                        "tipo_administrador",
                        "tipo_documento",
                        "numero_documento",
                    },
                )
        except zipfile.BadZipFile as error:
            raise MalformedDatasetError("not a ZIP archive") from error
        correlativos = [entity["numero_correlativo"] for entity in entities]
        if "" in correlativos or len(set(correlativos)) != len(correlativos):
            raise MalformedDatasetError("entities with a missing or repeated numero_correlativo")
        cuits = [cuit for entity in entities if (cuit := normalize(entity["cuit"]))]
        if len(set(cuits)) != len(cuits):
            raise MalformedDatasetError("entities with a repeated CUIT")
        if any(not row["numero_correlativo"] for row in authorities):
            raise MalformedDatasetError("authorities without numero_correlativo")
        by_correlativo: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in authorities:
            by_correlativo[row["numero_correlativo"]].append(
                {
                    "name": row["apellido_nombre"],
                    "role": row["tipo_administrador"],
                    "document_type": row["tipo_documento"],
                    "document_number": row["numero_documento"],
                }
            )
        for entity in entities:
            cuit = normalize(entity["cuit"])
            if cuit is None:
                continue
            officers = by_correlativo.get(entity["numero_correlativo"], [])
            company = {
                "cuit": cuit,
                "name": entity["razon_social"],
                "correlativo": entity["numero_correlativo"],
            }
            yield Record(
                ENTITY, cuit, {**company, "type": entity.get("tipo_societario", ""), "officers": officers}
            )
            roles_by_dni: dict[str, list[str]] = defaultdict(list)
            for officer in officers:
                if officer["document_type"] == "DNI" and officer["document_number"]:
                    roles_by_dni[officer["document_number"]].append(officer["role"])
            for dni, roles in roles_by_dni.items():
                yield Record(OFFICER, dni, {"company": company, "roles": sorted(set(roles))})


def _rows(archive: zipfile.ZipFile, name: str, required: set[str]) -> list[dict[str, str]]:
    try:
        content = archive.read(name).decode("utf-8-sig")
    except KeyError as error:
        raise MalformedDatasetError(f"{name} missing from the archive") from error
    reader = csv.DictReader(io.StringIO(content))
    if not required <= set(reader.fieldnames or ()):
        raise MalformedDatasetError(f"{name} lacks {sorted(required - set(reader.fieldnames or ()))}")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise MalformedDatasetError(f"{name} has rows that do not match the header")
    return [{k: str(v).strip() for k, v in row.items()} for row in rows]
