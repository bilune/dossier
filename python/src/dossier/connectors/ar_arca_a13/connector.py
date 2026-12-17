import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import httpx
from lxml import etree

from dossier.common.cuit import normalize
from dossier.connector_sdk.contract import (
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
from dossier.connector_sdk.deadline import DeadlineExceededError, budget
from dossier.connectors.ar_arca.soap import (
    RateLimitedError,
    SoapError,
    SoapFault,
    TransportError,
    call,
    dummy_health,
)
from dossier.connectors.ar_arca.wsaa import WsaaClient

SERVICE = "ws_sr_padron_a13"
NAMESPACE = "http://a13.soap.ws.server.puc.sr/"
TAX_IDS = "person.tax_ids"
IDENTITY = "person.identity"
STATUS = {"ACTIVO": "active", "INACTIVO": "inactive"}
NOT_FOUND_FAULT = "No existe persona"
TICKET_REJECTED = "Token invalido"
CALL_TIMEOUT_SECONDS = 10.0
DNI = re.compile(r"[0-9]{7,8}")


class ArcaPadronA13:
    manifest = Manifest(
        name="ar_arca_a13",
        version="0.1.0",
        country="ar",
        capabilities=frozenset({TAX_IDS, IDENTITY}),
        input_schemes=frozenset({"ar.dni", "ar.cuil", "ar.cuit"}),
        authority=Authority.AUTHORITATIVE,
        result_scope=ResultScope.PUBLIC,
        freshness={"decision": timedelta(hours=24), "prefill": timedelta(days=7)},
    )

    def __init__(self, http: httpx.Client, url: str, wsaa: WsaaClient, represented_cuit: str) -> None:
        self._http, self._url, self._wsaa, self._represented = http, url, wsaa, represented_cuit

    def fetch(self, req: Request, raw_sink: RawSink) -> Result:
        scheme, value = req.identifiers[0] if len(req.identifiers) == 1 else ("", "")
        if req.capability == TAX_IDS and scheme == "ar.dni" and DNI.fullmatch(value):
            operation, argument = "getIdPersonaListByDocumento", f"<documento>{value}</documento>"
        elif req.capability == IDENTITY and scheme in ("ar.cuil", "ar.cuit") and normalize(value):
            value = normalize(value) or value
            operation, argument = "getPersona", f"<idPersona>{value}</idPersona>"
        else:
            return Result(Outcome.INVALID_INPUT, error_detail="identifier does not fit the capability")
        try:
            ticket = self._wsaa.ticket(SERVICE, timeout=budget(req.deadline, CALL_TIMEOUT_SECONDS))
            body = (
                f'<a13:{operation} xmlns:a13="{NAMESPACE}"><token>{ticket.token}</token>'
                f"<sign>{ticket.sign}</sign><cuitRepresentada>{self._represented}</cuitRepresentada>"
                f"{argument}</a13:{operation}>"
            )
            response = call(self._http, self._url, body, timeout=budget(req.deadline, CALL_TIMEOUT_SECONDS))
        except DeadlineExceededError:
            return Result(Outcome.UNAVAILABLE, error_detail="deadline_exceeded")
        except RateLimitedError:
            return Result(Outcome.RATE_LIMITED, error_detail="HTTP 429")
        except SoapFault as fault:
            if NOT_FOUND_FAULT in str(fault):
                return Result(
                    Outcome.NOT_FOUND, snapshots=[raw_sink.put(fault.content, operation, "text/xml")]
                )
            if TICKET_REJECTED in str(fault):
                self._wsaa.invalidate(SERVICE)
            return Result(Outcome.UNAVAILABLE, error_detail="SoapFault")
        except TransportError as error:
            return Result(Outcome.UNAVAILABLE, error_detail=type(error).__name__)
        except SoapError:
            return Result(Outcome.PARSE_ERROR, error_detail="unreadable SOAP response")
        snapshot = raw_sink.put(response.content, operation, "text/xml")
        subject = (scheme, value)
        if operation == "getIdPersonaListByDocumento":
            facts = _tax_ids(response.root, subject, snapshot.sha256)
        else:
            facts = _identity(response.root, subject, snapshot.sha256)
        if facts is None:
            return Result(Outcome.PARSE_ERROR, snapshots=[snapshot], error_detail="inconsistent persona")
        return Result(Outcome.OK, facts=facts, snapshots=[snapshot])

    def probe(self) -> Health:
        return dummy_health(self._http, self._url, NAMESPACE)

    def golden_records(self) -> Sequence[tuple[Request, Sequence[Fact]]]:
        deadline = datetime.now(UTC) + timedelta(seconds=10)
        dni, cuil, two_keys = ("ar.dni", "90000001"), ("ar.cuil", "20900000015"), ("ar.dni", "90000008")
        return [
            (
                Request(TAX_IDS, [dni], "golden", deadline, "golden"),
                [Fact(dni, "person.tax_id", "20900000015", None)],
            ),
            (
                Request(TAX_IDS, [two_keys], "golden", deadline, "golden"),
                [
                    Fact(two_keys, "person.tax_id", "20900000082", None),
                    Fact(two_keys, "person.tax_id", "23900000081", None),
                ],
            ),
            (
                Request(IDENTITY, [cuil], "golden", deadline, "golden"),
                [
                    Fact(cuil, "person.last_name", "PEREYRA", None),
                    Fact(cuil, "person.first_name", "JUAN CARLOS", None),
                    Fact(cuil, "person.dni", "90000001", None),
                    Fact(cuil, "person.birth_date", "1975-03-14", None),
                    Fact(cuil, "person.status", "active", None, {"ar.estado_clave": "ACTIVO"}),
                    Fact(cuil, "person.deceased", False, None),
                ],
            ),
        ]


def _tax_ids(root: etree._Element, subject: tuple[str, str], sha256: str) -> list[Fact] | None:
    listed = root.find(f".//{{{NAMESPACE}}}getIdPersonaListByDocumentoResponse/idPersonaListReturn")
    if listed is None:
        return None
    keys = [normalize(k.text or "") for k in listed.iterfind("idPersona")]
    if not keys or None in keys:
        return None
    return [Fact(subject, "person.tax_id", key, sha256) for key in dict.fromkeys(keys) if key]


def _identity(root: etree._Element, subject: tuple[str, str], sha256: str) -> list[Fact] | None:
    persona = root.find(f".//{{{NAMESPACE}}}getPersonaResponse/personaReturn/persona")
    if persona is None or persona.findtext("idPersona") != subject[1]:
        return None
    birth_date, deceased_text = persona.findtext("fechaNacimiento"), persona.findtext("fechaFallecimiento")
    required = {
        "person.last_name": persona.findtext("apellido"),
        "person.first_name": persona.findtext("nombre"),
        "person.dni": persona.findtext("numeroDocumento"),
        "person.birth_date": _date(birth_date) if birth_date else None,
    }
    estado = persona.findtext("estadoClave")
    deceased_on = _date(deceased_text) if deceased_text else None
    if not all(required.values()) or not estado or (deceased_text and deceased_on is None):
        return None
    facts = [Fact(subject, field, value, sha256) for field, value in required.items()]
    facts.append(
        Fact(subject, "person.status", STATUS.get(estado, "unknown"), sha256, {"ar.estado_clave": estado})
    )
    facts.append(Fact(subject, "person.deceased", deceased_on is not None, sha256))
    if deceased_on:
        facts.append(Fact(subject, "person.deceased_on", deceased_on, sha256))
    return facts


def _date(value: str) -> str | None:
    """A13 sends dates as xsd:dateTime (with time and offset); facts keep the calendar date."""
    try:
        return datetime.fromisoformat(value).date().isoformat()
    except ValueError:
        return None
