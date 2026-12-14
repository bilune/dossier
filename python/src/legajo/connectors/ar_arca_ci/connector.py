import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import httpx
from lxml import etree

from legajo.common.cuit import is_valid
from legajo.connector_sdk.contract import (
    Authority,
    Fact,
    Health,
    Manifest,
    Outcome,
    RawSink,
    Request,
    Result,
    ResultScope,
)
from legajo.connectors.ar_arca_ci.soap import SoapError, SoapFault, TransportError, call
from legajo.connectors.ar_arca_ci.wsaa import WsaaClient

SERVICE = "ws_sr_constancia_inscripcion"
NAMESPACE = "http://a5.soap.ws.server.puc.sr/"
STATUS = {"ACTIVO": "active", "INACTIVO": "inactive"}


class ArcaConstancia:
    manifest = Manifest(
        name="ar_arca_ci",
        version="0.1.0",
        country="ar",
        capabilities=frozenset({"entity.tax_status"}),
        input_schemes=frozenset({"ar.cuit"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
        freshness={"entity.status": timedelta(hours=24)},
    )

    def __init__(self, http: httpx.Client, url: str, wsaa: WsaaClient, represented_cuit: str) -> None:
        self._http, self._url, self._wsaa, self._represented = http, url, wsaa, represented_cuit

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, cuit = req.identifiers[0]
        if scheme != "ar.cuit" or not is_valid(cuit):
            return Result(Outcome.INVALID_INPUT, error_detail="identifier is not a valid CUIT")
        try:
            ticket = self._wsaa.ticket(SERVICE)
            body = (
                f'<a5:getPersona_v2 xmlns:a5="{NAMESPACE}"><token>{ticket.token}</token>'
                f"<sign>{ticket.sign}</sign><cuitRepresentada>{self._represented}</cuitRepresentada>"
                f"<idPersona>{cuit}</idPersona></a5:getPersona_v2>"
            )
            response = call(self._http, self._url, body)
        except (TransportError, SoapFault) as error:
            return Result(Outcome.UNAVAILABLE, error_detail=type(error).__name__)
        except SoapError:
            return Result(Outcome.PARSE_ERROR, error_detail="unreadable SOAP response")
        snapshot = raw_sink.put(etree.tostring(response), "getPersona_v2", "text/xml")
        if response.find(".//errorConstancia") is not None:
            return Result(Outcome.NOT_FOUND, snapshots=[snapshot])
        general = response.find(".//datosGenerales")
        if general is None:
            return Result(Outcome.PARSE_ERROR, snapshots=[snapshot], error_detail="no datosGenerales")
        subject = ("ar.cuit", cuit)
        estado = general.findtext("estadoClave") or ""
        facts = [
            Fact(subject, "entity.legal_name", general.findtext("razonSocial"), snapshot.sha256),
            Fact(
                subject,
                "entity.status",
                STATUS.get(estado, "unknown"),
                snapshot.sha256,
                {"ar.estado_clave": estado},
            ),
        ]
        return Result(Outcome.OK, facts=facts, snapshots=[snapshot])

    def probe(self) -> Health:
        started = time.monotonic()
        try:
            response = call(self._http, self._url, f'<a5:dummy xmlns:a5="{NAMESPACE}"/>')
        except (TransportError, SoapError) as error:
            return Health(False, int((time.monotonic() - started) * 1000), type(error).__name__)
        servers = [response.findtext(f".//{name}") for name in ("appserver", "authserver", "dbserver")]
        return Health(
            all(s == "OK" for s in servers),
            int((time.monotonic() - started) * 1000),
            "/".join(map(str, servers)),
        )

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        subject = ("ar.cuit", "30799900013")
        request = Request(
            "entity.tax_status", [subject], "golden", datetime.now(UTC) + timedelta(seconds=10), "golden"
        )
        return [(request, [Fact(subject, "entity.status", "active", None)])]
