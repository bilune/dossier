"""RawSink writing snapshots to the S3-compatible evidence bucket (ADR 0017 P-1). Keys are content
addressed and objects are never overwritten; the bucket's Object Lock default retention makes each
one write-once."""

import base64
import hashlib
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from dossier.connector_sdk.contract import EvidenceUnavailableError, Snapshot

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

# Evidence writes happen inside a task's deadline, so they fail fast instead of retrying at length.
CLIENT_CONFIG = Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 2, "mode": "standard"})
ALREADY_STORED = "PreconditionFailed"


def s3_client(endpoint: str, access_key: str, secret_key: str) -> S3Client:
    return boto3.client(  # pyright: ignore[reportUnknownMemberType]
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=CLIENT_CONFIG,
    )


def blob_key(connector: str, digest: str) -> str:
    return f"snapshots/{connector}/{digest[:2]}/{digest}"


class S3Sink:
    def __init__(self, client: S3Client, bucket: str, connector: str, connector_version: str) -> None:
        self._client, self._bucket = client, bucket
        self._connector, self._version = connector, connector_version

    def put(self, payload: bytes, operation: str, content_type: str) -> Snapshot:
        digest = hashlib.sha256(payload).digest()
        key = blob_key(self._connector, digest.hex())
        try:
            # If-None-Match makes the write conditional, so concurrent writers of the same bytes
            # leave one version; S3 also checks the stored bytes against the digest.
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=payload,
                ContentType=content_type,
                ChecksumSHA256=base64.b64encode(digest).decode(),
                IfNoneMatch="*",
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != ALREADY_STORED:
                raise EvidenceUnavailableError(type(error).__name__) from error
        except BotoCoreError as error:
            raise EvidenceUnavailableError(type(error).__name__) from error
        return Snapshot(digest.hex(), operation, content_type, datetime.now(UTC), self._version, key)
