"""WSAA client: signs a login ticket request (TRA) as CMS and exchanges it for a token and sign.
Tickets last 12 hours and WSAA refuses new ones while one is valid, so they are cached."""

import base64
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7
from lxml import etree

from legajo.connectors.ar_arca_ci.credentials import Credentials
from legajo.connectors.ar_arca_ci.soap import SoapError, call


@dataclass(frozen=True)
class Ticket:
    token: str
    sign: str
    expires_at: datetime


class WsaaClient:
    def __init__(self, http: httpx.Client, url: str, credentials: Credentials) -> None:
        self._http, self._url, self._credentials = http, url, credentials
        self._tickets: dict[str, Ticket] = {}

    def ticket(self, service: str, timeout: float | None = None) -> Ticket:
        cached = self._tickets.get(service)
        if cached and cached.expires_at - timedelta(minutes=5) > datetime.now(UTC):
            return cached
        ticket = self._login(service, timeout)
        self._tickets[service] = ticket
        return ticket

    def invalidate(self, service: str) -> None:
        """Drop a cached ticket the service rejected, so the next call logs in again."""
        self._tickets.pop(service, None)

    def _login(self, service: str, timeout: float | None) -> Ticket:
        body = f'<loginCms xmlns="http://wsaa.view.sua.dvadac.desein.afip.gov"><in0>{self._signed_tra(service)}</in0></loginCms>'
        root = call(self._http, self._url, body, timeout).root
        returned = root.findtext(".//{*}loginCmsReturn") or root.findtext(".//loginCmsReturn")
        if not returned:
            raise SoapError("loginCms returned no ticket")
        try:
            ticket = etree.fromstring(returned.encode())
            expires_at = datetime.fromisoformat(ticket.findtext("header/expirationTime") or "")
        except (etree.XMLSyntaxError, ValueError) as error:
            raise SoapError("unreadable login ticket") from error
        token, sign = ticket.findtext("credentials/token"), ticket.findtext("credentials/sign")
        if not token or not sign or expires_at.tzinfo is None:
            raise SoapError("incomplete login ticket")
        return Ticket(token, sign, expires_at)

    def _signed_tra(self, service: str) -> str:
        now = datetime.now(UTC)
        tra = (
            f'<?xml version="1.0" encoding="UTF-8"?><loginTicketRequest version="1.0"><header>'
            f"<uniqueId>{secrets.randbelow(2**31)}</uniqueId>"
            f"<generationTime>{(now - timedelta(minutes=1)).isoformat()}</generationTime>"
            f"<expirationTime>{(now + timedelta(minutes=10)).isoformat()}</expirationTime>"
            f"</header><service>{service}</service></loginTicketRequest>"
        )
        cms = (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(tra.encode())
            .add_signer(self._credentials.certificate, self._credentials.key, hashes.SHA256())
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.Binary])
        )
        return base64.b64encode(cms).decode()
