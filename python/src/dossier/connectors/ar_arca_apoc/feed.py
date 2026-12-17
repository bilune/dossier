from collections.abc import Iterator
from datetime import UTC, date, datetime

import httpx
from lxml import etree

from dossier.common.cuit import normalize
from dossier.connector_sdk.mirror import Download, Record
from dossier.connectors.ar_arca.soap import call
from dossier.connectors.ar_arca.wsaa import WsaaClient

SOURCE = "ar_arca_apoc"
VERSION = "0.1.0"
SERVICE = "wsapoc"
NAMESPACE = "http://ar.gob.afip.wsapoc/"
KIND = "apocrifo"
DOWNLOAD_TIMEOUT_SECONDS = 60.0


class MalformedListError(Exception):
    pass


class ApocFeed:
    source = SOURCE
    version = VERSION

    def __init__(self, http: httpx.Client, url: str, wsaa: WsaaClient, represented_cuit: str) -> None:
        self._http, self._url, self._wsaa, self._represented = http, url, wsaa, represented_cuit

    def download(self) -> Download:
        ticket = self._wsaa.ticket(SERVICE)
        body = (
            f'<apoc:GetAll xmlns:apoc="{NAMESPACE}"><authRequest><token>{ticket.token}</token>'
            f"<sign>{ticket.sign}</sign><cuitRepresentada>{self._represented}</cuitRepresentada>"
            "</authRequest></apoc:GetAll>"
        )
        response = call(self._http, self._url, body, timeout=DOWNLOAD_TIMEOUT_SECONDS)
        # wsapoc publishes current cases without a list date, so the list is as of its download.
        return Download(response.content, "GetAll", "text/xml", datetime.now(UTC).date())

    def parse(self, download: Download) -> Iterator[Record]:
        root = etree.fromstring(download.payload)
        result = root.find(f".//{{{NAMESPACE}}}GetAllResponse/GetAllResult")
        if result is None:
            raise MalformedListError("no GetAllResult")
        for entry in result.iterchildren("*"):
            if entry.tag != "apocrifo":
                raise MalformedListError(f"unexpected {entry.tag} in GetAllResult")
            cuit = normalize(entry.findtext("cuit") or "")
            published_on = _date(entry.findtext("fechaPublicacion"))
            if cuit is None or published_on is None:
                raise MalformedListError("entry without a valid CUIT or publication date")
            yield Record(KIND, cuit, {"name": entry.findtext("denominacion"), "published_on": published_on})


def _date(value: str | None) -> str | None:
    try:
        return date.fromisoformat((value or "")[:10]).isoformat()
    except ValueError:
        return None
