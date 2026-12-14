"""FastAPI app simulating the external sources: ARCA WSAA and the constancia de inscripción service."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel, Field

from legajo.sim import soap
from legajo.sim.control import Control, Failure
from legajo.sim.dataset import TAXPAYERS
from legajo.sim.wsaa import TICKET_LIFETIME, WsaaError, login_ticket, ticket_response, utcnow

XML = "text/xml; charset=utf-8"
CONSTANCIA_NS = "http://a5.soap.ws.server.puc.sr/"
CONSTANCIA_SERVICE = "ws_sr_constancia_inscripcion"


@dataclass(frozen=True)
class IssuedTicket:
    sign: str
    service: str
    expires_at: datetime

    def accepts(self, sign: str, service: str, now: datetime) -> bool:
        return sign == self.sign and service == self.service and now < self.expires_at


class InjectRequest(BaseModel):
    """Without count or seconds the failure lasts until the service is cleared."""

    service: str
    failure: Failure
    count: int | None = Field(default=None, ge=1)
    seconds: float | None = Field(default=None, gt=0)


class ClearRequest(BaseModel):
    service: str


def create_app(trusted_certificates: set[bytes], clock: Callable[[], datetime] = utcnow) -> FastAPI:
    app = FastAPI(title="legajo source simulator")
    control = Control()
    tickets: dict[str, IssuedTicket] = {}

    def injected(service: str) -> Response | None:
        failure = control.take(service)
        if failure is Failure.UNAVAILABLE:
            return Response(status_code=503)
        if failure is Failure.RATE_LIMITED:
            return Response(status_code=429)
        if failure is Failure.SOAP_FAULT:
            return Response(soap.fault("soap:Server", "Internal error"), status_code=500, media_type=XML)
        if failure is Failure.MALFORMED:
            return Response("<not-xml", media_type=XML)
        return None

    @app.post("/_control/inject", status_code=204)
    def inject(body: InjectRequest) -> None:
        control.inject(body.service, body.failure, body.count, body.seconds)

    @app.post("/_control/clear", status_code=204)
    def clear(body: ClearRequest) -> None:
        control.clear(body.service)

    @app.post("/_control/reset", status_code=204)
    def reset() -> None:
        control.reset()

    @app.post("/arca/wsaa")
    async def wsaa(request: Request) -> Response:
        if failure := injected("wsaa"):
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

    @app.post("/arca/constancia")
    async def constancia(request: Request) -> Response:
        if failure := injected("constancia"):
            return failure
        call = soap.body_element(await request.body())
        operation = etree_local_name(call.tag)
        if operation == "dummy":
            ok = "<appserver>OK</appserver><authserver>OK</authserver><dbserver>OK</dbserver>"
            dummy = (
                f'<ns2:dummyResponse xmlns:ns2="{CONSTANCIA_NS}"><return>{ok}</return></ns2:dummyResponse>'
            )
            return Response(soap.envelope(dummy), media_type=XML)
        issued = tickets.get(soap.local_text(call, "token"))
        if not issued or not issued.accepts(soap.local_text(call, "sign"), CONSTANCIA_SERVICE, clock()):
            return Response(soap.fault("soap:Server", "Token invalido"), status_code=500, media_type=XML)
        cuit = soap.local_text(call, "idPersona")
        taxpayer = TAXPAYERS.get(cuit)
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

    return app


def etree_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]
