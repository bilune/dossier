import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import httpx

from legajo.common.cuit import normalize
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
from legajo.connectors.ar_arca_ci.soap import RateLimitedError, SoapError, SoapFault, TransportError, call
from legajo.connectors.ar_arca_ci.wsaa import WsaaClient

SERVICE = "ws_sr_constancia_inscripcion"
NAMESPACE = "http://a5.soap.ws.server.puc.sr/"
STATUS = {"ACTIVO": "active", "INACTIVO": "inactive"}
TICKET_REJECTED = "Token invalido"
CALL_TIMEOUT_SECONDS = 10.0


class DeadlineExceededError(Exception):
    pass


def _budget(deadline: datetime) -> float:
    """Timeout for the next call: what is left of the deadline, capped per call."""
    remaining = (deadline - datetime.now(UTC)).total_seconds()
    if remaining <= 0:
        raise DeadlineExceededError
    return min(remaining, CALL_TIMEOUT_SECONDS)


class ArcaConstancia:
    manifest = Manifest(
        name="ar_arca_ci",
        version="0.1.0",
        country="ar",
        capabilities=frozenset({"entity.tax_status"}),
        input_schemes=frozenset({"ar.cuit"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
        freshness={"decision": timedelta(hours=24), "prefill": timedelta(days=7)},
    )

    def __init__(self, http: httpx.Client, url: str, wsaa: WsaaClient, represented_cuit: str) -> None:
        self._http, self._url, self._wsaa, self._represented = http, url, wsaa, represented_cuit

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if req.identifiers else ("", "")
        cuit = normalize(value) if scheme == "ar.cuit" else None
        if cuit is None:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier is not a valid CUIT")
        try:
            ticket = self._wsaa.ticket(SERVICE, timeout=_budget(req.deadline))
            body = (
                f'<a5:getPersona_v2 xmlns:a5="{NAMESPACE}"><token>{ticket.token}</token>'
                f"<sign>{ticket.sign}</sign><cuitRepresentada>{self._represented}</cuitRepresentada>"
                f"<idPersona>{cuit}</idPersona></a5:getPersona_v2>"
            )
            response = call(self._http, self._url, body, timeout=_budget(req.deadline))
        except DeadlineExceededError:
            return Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
        except RateLimitedError:
            return Result(Outcome.RATE_LIMITED, error_detail="HTTP 429")
        except SoapFault as fault:
            if TICKET_REJECTED in str(fault):
                self._wsaa.invalidate(SERVICE)
            return Result(Outcome.UNAVAILABLE, error_detail="SoapFault")
        except TransportError as error:
            return Result(Outcome.UNAVAILABLE, error_detail=type(error).__name__)
        except SoapError:
            return Result(Outcome.PARSE_ERROR, error_detail="unreadable SOAP response")
        snapshot = raw_sink.put(response.content, "getPersona_v2", "text/xml")
        if response.root.find(".//errorConstancia") is not None:
            return Result(Outcome.NOT_FOUND, snapshots=[snapshot])
        general = response.root.find(".//datosGenerales")
        legal_name = general.findtext("razonSocial") if general is not None else None
        estado = general.findtext("estadoClave") if general is not None else None
        if general is None or general.findtext("idPersona") != cuit or not legal_name or not estado:
            return Result(
                Outcome.PARSE_ERROR, snapshots=[snapshot], error_detail="inconsistent datosGenerales"
            )
        subject = ("ar.cuit", cuit)
        facts = [
            Fact(subject, "entity.legal_name", legal_name, snapshot.sha256),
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
            response = call(self._http, self._url, f'<a5:dummy xmlns:a5="{NAMESPACE}"/>').root
        except (TransportError, SoapError, RateLimitedError) as error:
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
        expected = [
            Fact(subject, "entity.legal_name", "PAMPA SUR LOGISTICA S.R.L.", None),
            Fact(subject, "entity.status", "active", None, {"ar.estado_clave": "ACTIVO"}),
        ]
        return [(request, expected)]
