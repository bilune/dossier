import time
from dataclasses import dataclass

import httpx
from lxml import etree

from dossier.connector_sdk.contract import Health

SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"


class SoapError(Exception):
    """The service answered, but with a fault or a body that cannot be read."""


class SoapFault(SoapError):
    """The service answered with a SOAP fault, usually a transient server-side problem. Some services
    report "no such record" as a fault too, so the answer's bytes travel with it."""

    def __init__(self, message: str, content: bytes) -> None:
        super().__init__(message)
        self.content = content


class TransportError(Exception):
    """The service could not be reached or answered with a server error."""


class RateLimitedError(Exception):
    """The service answered HTTP 429."""


@dataclass(frozen=True)
class SoapResponse:
    root: etree._Element
    content: bytes  # the bytes as received, for the raw snapshot


def call(http: httpx.Client, url: str, body: str, timeout: float | None = None) -> SoapResponse:
    envelope = f'<soap:Envelope xmlns:soap="{SOAP_ENV}"><soap:Body>{body}</soap:Body></soap:Envelope>'
    headers = {"Content-Type": "text/xml; charset=utf-8"}
    try:
        response = http.post(
            url, content=envelope, headers=headers, timeout=timeout or httpx.USE_CLIENT_DEFAULT
        )
    except httpx.HTTPError as error:
        raise TransportError(type(error).__name__) from error
    if response.status_code == 429:
        raise RateLimitedError
    if response.status_code >= 500 and b"Fault" not in response.content:
        raise TransportError(f"HTTP {response.status_code}")
    try:
        root = etree.fromstring(response.content)
    except etree.XMLSyntaxError as error:
        raise SoapError("unreadable response") from error
    fault = root.find(f".//{{{SOAP_ENV}}}Fault")
    if fault is not None:
        raise SoapFault(fault.findtext("faultstring") or "SOAP fault", response.content)
    return SoapResponse(root, response.content)


def dummy_health(http: httpx.Client, url: str, namespace: str) -> Health:
    """ARCA's `dummy` operation: health of the app, auth and database servers, no ticket needed."""
    started = time.monotonic()
    try:
        response = call(http, url, f'<ns:dummy xmlns:ns="{namespace}"/>').root
    except (TransportError, SoapError, RateLimitedError) as error:
        return Health(False, int((time.monotonic() - started) * 1000), type(error).__name__)
    servers = [response.findtext(f".//{name}") for name in ("appserver", "authserver", "dbserver")]
    return Health(
        all(s == "OK" for s in servers), int((time.monotonic() - started) * 1000), "/".join(map(str, servers))
    )
