"""Simulated ARCA web services: WSAA, constancia de inscripción and padrón A13."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fastapi import APIRouter, Request, Response
from lxml import etree

from dossier.sim import soap
from dossier.sim.control import Control
from dossier.sim.dataset import APOCRIFOS, PEOPLE, TAXPAYERS, Person
from dossier.sim.wsaa import TICKET_LIFETIME, WsaaError, login_ticket, ticket_response

XML = soap.XML
CONSTANCIA_NS = "http://a5.soap.ws.server.puc.sr/"
CONSTANCIA_SERVICE = "ws_sr_constancia_inscripcion"
A13_NS = "http://a13.soap.ws.server.puc.sr/"
A13_SERVICE = "ws_sr_padron_a13"
APOC_NS = "http://ar.gob.afip.wsapoc/"
APOC_SERVICE = "wsapoc"
DUMMY_OK = "<appserver>OK</appserver><authserver>OK</authserver><dbserver>OK</dbserver>"


@dataclass(frozen=True)
class IssuedTicket:
    sign: str
    service: str
    expires_at: datetime

    def accepts(self, sign: str, service: str, now: datetime) -> bool:
        return sign == self.sign and service == self.service and now < self.expires_at


def router(control: Control, trusted_certificates: set[bytes], clock: Callable[[], datetime]) -> APIRouter:
    api = APIRouter()
    tickets: dict[str, IssuedTicket] = {}

    def authorized(call: etree._Element, service: str) -> bool:
        issued = tickets.get(soap.local_text(call, "token"))
        return bool(issued and issued.accepts(soap.local_text(call, "sign"), service, clock()))

    def dummy(namespace: str) -> Response:
        body = f'<ns2:dummyResponse xmlns:ns2="{namespace}"><return>{DUMMY_OK}</return></ns2:dummyResponse>'
        return Response(soap.envelope(body), media_type=XML)

    @api.post("/arca/wsaa")
    async def wsaa(request: Request) -> Response:
        if failure := control.response("wsaa"):
            return failure
        call = soap.body_element(await request.body())
        try:
            token, sign, service = login_ticket(soap.local_text(call, "in0"), trusted_certificates, clock())
        except WsaaError as error:
            return Response(soap.fault(f"ns1:{error}", str(error)), status_code=500, media_type=XML)
        issued_at = clock()
        tickets[token] = IssuedTicket(sign, service, issued_at + TICKET_LIFETIME)
        ticket = ticket_response(token, sign, issued_at)
        escaped = ticket.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Response(
            soap.envelope(f"<loginCmsResponse><loginCmsReturn>{escaped}</loginCmsReturn></loginCmsResponse>"),
            media_type=XML,
        )

    @api.post("/arca/constancia")
    async def constancia(request: Request) -> Response:
        if failure := control.response("constancia"):
            return failure
        call = soap.body_element(await request.body())
        if soap.local_name(call.tag) == "dummy":
            return dummy(CONSTANCIA_NS)
        if not authorized(call, CONSTANCIA_SERVICE):
            return Response(soap.fault("soap:Server", "Token invalido"), status_code=500, media_type=XML)
        taxpayer = TAXPAYERS.get(soap.local_text(call, "idPersona"))
        if taxpayer is None:
            persona = "<errorConstancia><error>No existe persona con ese Id</error></errorConstancia>"
        else:
            persona = (
                f"<datosGenerales><idPersona>{taxpayer.cuit}</idPersona>"
                f"<razonSocial>{taxpayer.legal_name}</razonSocial><estadoClave>{taxpayer.status}</estadoClave>"
                f"<tipoPersona>{taxpayer.person_type}</tipoPersona></datosGenerales>"
            )
        response = (
            f'<ns2:getPersona_v2Response xmlns:ns2="{CONSTANCIA_NS}"><personaReturn>{persona}</personaReturn>'
        )
        return Response(soap.envelope(f"{response}</ns2:getPersona_v2Response>"), media_type=XML)

    @api.post("/arca/a13")
    async def a13(request: Request) -> Response:
        if failure := control.response("a13"):
            return failure
        call = soap.body_element(await request.body())
        operation = soap.local_name(call.tag)
        if operation == "dummy":
            return dummy(A13_NS)
        if not authorized(call, A13_SERVICE):
            return Response(soap.fault("soap:Server", "Token invalido"), status_code=500, media_type=XML)
        if operation == "getIdPersonaListByDocumento":
            ids = [p.cuil for p in PEOPLE.values() if p.dni == soap.local_text(call, "documento")]
            if not ids:
                return Response(
                    soap.fault("soap:Server", "No existe persona con ese documento"), 500, media_type=XML
                )
            listed = "".join(f"<idPersona>{i}</idPersona>" for i in ids)
            body = f"<idPersonaListReturn><metadata/>{listed}</idPersonaListReturn>"
        elif operation == "getPersona":
            person = PEOPLE.get(soap.local_text(call, "idPersona"))
            if person is None:
                return Response(
                    soap.fault("soap:Server", "No existe persona con ese Id"), 500, media_type=XML
                )
            body = f"<personaReturn><metadata/>{_a13_persona(person)}</personaReturn>"
        else:
            return Response(soap.fault("soap:Client", f"Unknown operation {operation}"), 500, media_type=XML)
        response = f'<ns2:{operation}Response xmlns:ns2="{A13_NS}">{body}</ns2:{operation}Response>'
        return Response(soap.envelope(response), media_type=XML)

    @api.post("/arca/apoc")
    async def apoc(request: Request) -> Response:
        if failure := control.response("apoc"):
            return failure
        call = soap.body_element(await request.body())
        operation = soap.local_name(call.tag)
        if operation == "dummy":
            return dummy(APOC_NS)
        if not authorized(call, APOC_SERVICE):
            return Response(soap.fault("soap:Server", "Token invalido"), status_code=500, media_type=XML)
        if operation != "GetAll":
            return Response(soap.fault("soap:Client", f"Unknown operation {operation}"), 500, media_type=XML)
        listed = "".join(
            f"<apocrifo><cuit>{a.cuit}</cuit><denominacion>{a.name}</denominacion>"
            f"<fechaCondicionApocrifo>{a.flagged_on}</fechaCondicionApocrifo>"
            f"<fechaPublicacion>{a.published_on}</fechaPublicacion></apocrifo>"
            for a in APOCRIFOS
        )
        result = f"<GetAllResult>{listed}</GetAllResult>"
        response = f'<ns2:GetAllResponse xmlns:ns2="{APOC_NS}">{result}</ns2:GetAllResponse>'
        return Response(soap.envelope(response), media_type=XML)

    return api


def _a13_persona(person: Person) -> str:
    deceased = (
        f"<fechaFallecimiento>{person.deceased_on}T00:00:00-03:00</fechaFallecimiento>"
        if person.deceased_on
        else ""
    )
    return (
        f"<persona><apellido>{person.last_name}</apellido><nombre>{person.first_name}</nombre>"
        f"<estadoClave>{person.status}</estadoClave><idPersona>{person.cuil}</idPersona>"
        f"<tipoClave>{person.key_type}</tipoClave><tipoPersona>FISICA</tipoPersona>"
        f"<tipoDocumento>DNI</tipoDocumento><numeroDocumento>{person.dni}</numeroDocumento>"
        f"<fechaNacimiento>{person.birth_date}T00:00:00-03:00</fechaNacimiento>{deceased}</persona>"
    )
