"""RawSink writing snapshots to the S3-compatible evidence bucket (ADR 0017 P-1). Keys are content
addressed and objects are never overwritten; the bucket's Object Lock default retention makes each
one write-once."""

import base64
import hashlib
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError
from mypy_boto3_s3 import S3Client

from legajo.connector_sdk.contract import Snapshot


def s3_client(endpoint: str, access_key: str, secret_key: str) -> S3Client:
    return boto3.client(  # pyright: ignore[reportUnknownMemberType]
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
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
        if not self._exists(key):
            # S3 checks the bytes it stores against this digest and refuses the write on a mismatch.
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=payload,
                ContentType=content_type,
                ChecksumSHA256=base64.b64encode(digest).decode(),
            )
        return Snapshot(digest.hex(), operation, content_type, datetime.now(UTC), self._version, key)

    def _exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise
        return True
