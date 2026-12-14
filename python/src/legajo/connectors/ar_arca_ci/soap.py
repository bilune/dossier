import httpx
from lxml import etree

SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"


class SoapError(Exception):
    """The service answered, but with a fault or a body that cannot be read."""


class SoapFault(SoapError):
    """The service answered with a SOAP fault, usually a transient server-side problem."""


class TransportError(Exception):
    """The service could not be reached or answered with a server error."""


def call(http: httpx.Client, url: str, body: str) -> etree._Element:
    envelope = f'<soap:Envelope xmlns:soap="{SOAP_ENV}"><soap:Body>{body}</soap:Body></soap:Envelope>'
    try:
        response = http.post(url, content=envelope, headers={"Content-Type": "text/xml; charset=utf-8"})
    except httpx.HTTPError as error:
        raise TransportError(type(error).__name__) from error
    if response.status_code >= 500 and b"Fault" not in response.content:
        raise TransportError(f"HTTP {response.status_code}")
    try:
        root = etree.fromstring(response.content)
    except etree.XMLSyntaxError as error:
        raise SoapError("unreadable response") from error
    fault = root.find(f".//{{{SOAP_ENV}}}Fault")
    if fault is not None:
        raise SoapFault(fault.findtext("faultstring") or "SOAP fault")
    return root
