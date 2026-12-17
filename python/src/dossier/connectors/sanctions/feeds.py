import csv
import io
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime

import httpx
from lxml import etree

from dossier.connector_sdk.mirror import Download, Record
from dossier.connectors.sanctions.entries import Entry, records

DOWNLOAD_TIMEOUT_SECONDS = 120.0
ALIAS = re.compile(r"a\.k\.a\. '([^']+)'")
UPDATED = re.compile(r"Actualizado al (\d{2})/(\d{2})/(\d{4})")


class MalformedListError(Exception):
    pass


def _get(http: httpx.Client, url: str) -> bytes:
    response = http.get(url, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.content


def _html(payload: bytes) -> etree._Element:
    return etree.fromstring(payload, etree.HTMLParser(encoding="utf-8"))


def _text(element: etree._Element) -> str:
    return "".join(str(text) for text in element.itertext())


def _require(entries: list[Entry]) -> list[Entry]:
    if any(not e.id or not e.names or not e.names[0].strip() for e in entries):
        raise MalformedListError("entry without an identifier or a name")
    return entries


class UnConsolidatedFeed:
    source = "un_sc_list"
    version = "0.1.0"

    def __init__(self, http: httpx.Client, url: str) -> None:
        self._http, self._url = http, url

    def download(self) -> Download:
        payload = _get(self._http, self._url)
        generated = etree.fromstring(payload).get("dateGenerated", "")
        try:
            source_date = datetime.fromisoformat(generated.replace("Z", "+00:00")).date()
        except ValueError as error:
            raise MalformedListError("no dateGenerated") from error
        return Download(payload, "consolidated.xml", "application/xml", source_date)

    def parse(self, download: Download) -> Iterator[Record]:
        root = etree.fromstring(download.payload)
        if root.tag != "CONSOLIDATED_LIST":
            raise MalformedListError(f"unexpected root {root.tag}")
        if root.find("INDIVIDUALS/INDIVIDUAL") is None or root.find("ENTITIES/ENTITY") is None:
            raise MalformedListError("INDIVIDUALS or ENTITIES section missing or empty")
        entries = [
            Entry(
                node.findtext("DATAID") or "",
                "individual" if node.tag == "INDIVIDUAL" else "entity",
                [
                    " ".join(
                        filter(
                            None,
                            (
                                node.findtext(part)
                                for part in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")
                            ),
                        )
                    ),
                    *(alias.text or "" for alias in node.iterfind(".//ALIAS_NAME") if alias.text),
                ],
                [node.findtext("REFERENCE_NUMBER") or ""],
                node.findtext("LISTED_ON") or "",
            )
            for node in root.iterfind("./INDIVIDUALS/INDIVIDUAL")
        ] + [
            Entry(
                node.findtext("DATAID") or "",
                "entity",
                [
                    node.findtext("FIRST_NAME") or "",
                    *(a.text or "" for a in node.iterfind(".//ALIAS_NAME") if a.text),
                ],
                [node.findtext("REFERENCE_NUMBER") or ""],
                node.findtext("LISTED_ON") or "",
            )
            for node in root.iterfind("./ENTITIES/ENTITY")
        ]
        return records(_require(entries))


class OfacSdnFeed:
    source = "us_ofac_sdn"
    version = "0.1.0"

    def __init__(self, http: httpx.Client, url: str) -> None:
        self._http, self._url = http, url

    def download(self) -> Download:
        # sdn.csv carries no publication date, so the list is as of its download.
        return Download(_get(self._http, self._url), "sdn.csv", "text/csv", datetime.now(UTC).date())

    def parse(self, download: Download) -> Iterator[Record]:
        entries: list[Entry] = []
        for row in csv.reader(io.StringIO(download.payload.decode("utf-8"))):
            if not row or row[0].strip() == "\x1a":
                continue
            if len(row) != 12:
                raise MalformedListError("sdn.csv rows have 12 columns")
            ent_num, name, sdn_type, program, *_, remarks = (cell.strip() for cell in row)
            entries.append(
                Entry(
                    ent_num,
                    "individual" if sdn_type == "individual" else "entity",
                    [name, *ALIAS.findall(remarks)],
                    [p.strip() for p in program.strip("[]").split("] [")],
                    "",
                )
            )
        return records(_require(entries))


class RepetFeed:
    source = "ar_repet"
    version = "0.1.0"

    def __init__(self, http: httpx.Client, url: str) -> None:
        self._http, self._url = http, url

    def download(self) -> Download:
        payload = _get(self._http, self._url)
        found = UPDATED.search(_text(_html(payload)))
        if not found:
            raise MalformedListError("no 'Actualizado al' date")
        day, month, year = (int(g) for g in found.groups())
        return Download(payload, "listado", "text/html", date(year, month, day))

    def parse(self, download: Download) -> Iterator[Record]:
        table = _html(download.payload).find(".//table[@id='repet']")
        if table is None:
            raise MalformedListError("no designations table")
        entries: list[Entry] = []
        for row in table.iterfind("./tbody/tr"):
            cells = [_text(cell).strip() for cell in row.iterfind("td")]
            if len(cells) != 6:
                raise MalformedListError("designation rows have 6 cells")
            kind, entry_id, name, aliases, origin, listed_on = cells
            entries.append(
                Entry(
                    entry_id,
                    "individual" if kind == "Persona" else "entity",
                    [name, *(a.strip() for a in aliases.split(",") if a.strip())],
                    [origin],
                    listed_on,
                )
            )
        return records(_require(entries))
