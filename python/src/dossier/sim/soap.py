from lxml import etree

SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
XML = "text/xml; charset=utf-8"


def envelope(body: str) -> str:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><soap:Envelope xmlns:soap="{SOAP_ENV}">'
        f"<soap:Body>{body}</soap:Body></soap:Envelope>"
    )


def fault(code: str, message: str) -> str:
    return envelope(
        f"<soap:Fault><faultcode>{code}</faultcode><faultstring>{message}</faultstring></soap:Fault>"
    )


def body_element(xml: bytes) -> etree._Element:
    root = etree.fromstring(xml)
    body = root.find(f"{{{SOAP_ENV}}}Body")
    if body is None or len(body) == 0:
        raise ValueError("no SOAP body")
    return body[0]


def local_text(element: etree._Element, name: str) -> str:
    found = element.find(f".//{{*}}{name}")
    if found is None:
        found = element.find(f".//{name}")
    return (found.text or "") if found is not None else ""


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]
