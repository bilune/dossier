from dataclasses import dataclass

import httpx
from lxml import etree

SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"


class SoapError(Exception):
    """The service answered, but with a fault or a body that cannot be read."""


class SoapFault(SoapError):
    """The service answered with a SOAP fault, usually a transient server-side problem."""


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
        raise SoapFault(fault.findtext("faultstring") or "SOAP fault")
    return SoapResponse(root, response.content)
