import csv
import io
from collections.abc import Iterator

import httpx

from legajo.common.cuit import normalize
from legajo.connector_sdk.mirror import Download, Record
from legajo.connectors.ckan import latest_resource

SOURCE = "ar_rns"
VERSION = "0.1.0"
PACKAGE = "registro-nacional-sociedades"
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
            cuit = normalize(row["cuit"])
            if cuit is None:
                raise MalformedDatasetError("row without a valid CUIT")
            yield Record(KIND, cuit, {k: (v or "").strip() for k, v in row.items() if k})
