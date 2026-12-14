"""Simulated ARCA WSAA: loginCms takes a CMS-signed login ticket request and returns a ticket.

The signer certificate inside the CMS must be one the simulator trusts and the TRA must name the
requested service and a valid time window. Unlike the real service, the CMS signature itself is not
verified: the cryptography library has no PKCS#7 verification API."""

import base64
import secrets
from datetime import UTC, datetime, timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import pkcs7
from lxml import etree


class WsaaError(ValueError):
    pass


def login_ticket(cms_b64: str, trusted: set[bytes], now: datetime) -> tuple[str, str, str]:
    """Return (token, sign, service) for a valid CMS, or raise WsaaError."""
    cms = base64.b64decode(cms_b64)
    certificates = pkcs7.load_der_pkcs7_certificates(cms)
    if not any(fingerprint(c) in trusted for c in certificates):
        raise WsaaError("cms.cert.untrusted")
    tra = etree.fromstring(_signed_content(cms))
    service = tra.findtext("service") or ""
    generation = datetime.fromisoformat(tra.findtext("header/generationTime") or "")
    expiration = datetime.fromisoformat(tra.findtext("header/expirationTime") or "")
    if not (generation <= now <= expiration) or not service:
        raise WsaaError("xml.bad")
    return secrets.token_urlsafe(24), secrets.token_urlsafe(16), service


TICKET_LIFETIME = timedelta(hours=12)


def ticket_response(token: str, sign: str, now: datetime) -> str:
    expiration = now + TICKET_LIFETIME
    return (
        '<?xml version="1.0" encoding="UTF-8"?><loginTicketResponse version="1.0"><header>'
        f"<generationTime>{now.isoformat()}</generationTime><expirationTime>{expiration.isoformat()}"
        f"</expirationTime></header><credentials><token>{token}</token><sign>{sign}</sign></credentials>"
        "</loginTicketResponse>"
    )


def fingerprint(certificate: x509.Certificate) -> bytes:
    return certificate.fingerprint(hashes.SHA256())


def _signed_content(cms: bytes) -> bytes:
    start, end = cms.find(b"<loginTicketRequest"), cms.find(b"</loginTicketRequest>")
    if start < 0 or end < 0:
        raise WsaaError("xml.bad")
    return cms[start : end + len(b"</loginTicketRequest>")]


def utcnow() -> datetime:
    return datetime.now(UTC)
