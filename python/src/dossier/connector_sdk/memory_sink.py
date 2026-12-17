import hashlib
from datetime import UTC, datetime

from dossier.connector_sdk.contract import Snapshot


class MemorySink:
    """RawSink that keeps payloads in memory; the evidence-store sink replaces it in production."""

    def __init__(self, connector_version: str) -> None:
        self.connector_version = connector_version
        self.payloads: dict[str, bytes] = {}

    def put(self, payload: bytes, operation: str, content_type: str) -> Snapshot:
        digest = hashlib.sha256(payload).hexdigest()
        self.payloads[digest] = payload
        return Snapshot(
            digest, operation, content_type, datetime.now(UTC), self.connector_version, f"memory/{digest}"
        )
