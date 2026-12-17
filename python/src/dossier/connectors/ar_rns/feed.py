import csv
import io
from collections.abc import Iterator

import httpx

from dossier.common.cuit import normalize
from dossier.connector_sdk.mirror import Download, Record
from dossier.connectors.ckan import latest_resource

SOURCE = "ar_rns"
VERSION = "0.1.0"
PACKAGE = "registro-nacional-de-sociedades"
KIND = "company"
REQUIRED = {"cuit", "razon_social", "tipo_societario", "dom_fiscal_estado_domicilio"}


class MalformedDatasetError(Exception):
    pass


class RnsFeed:
    source = SOURCE
    version = VERSION

    def __init__(self, http: httpx.Client, portal: str) -> None:
        self._http, self._portal = http, portal

    def download(self) -> Download:
        return latest_resource(self._http, self._portal, PACKAGE, "CSV", "text/csv")

    def parse(self, download: Download) -> Iterator[Record]:
        reader = csv.DictReader(io.StringIO(download.payload.decode("utf-8-sig")))
        if not set(reader.fieldnames or ()) >= REQUIRED:
            raise MalformedDatasetError(f"missing columns {sorted(REQUIRED - set(reader.fieldnames or ()))}")
        for row in reader:
            # DictReader pads short rows with None and files extra cells under None.
            if None in row or None in row.values():
                raise MalformedDatasetError(f"row {reader.line_num} does not match the header")
            cuit = normalize(row["cuit"])
            if cuit is None:
                raise MalformedDatasetError("row without a valid CUIT")
            yield Record(KIND, cuit, {k: str(v).strip() for k, v in row.items()})
