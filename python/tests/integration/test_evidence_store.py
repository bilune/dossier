import hashlib
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from botocore.exceptions import ClientError
from mypy_boto3_s3 import S3Client

from dossier.common.settings import settings
from dossier.connector_sdk.contract import EvidenceUnavailableError
from dossier.connector_sdk.evidence import S3Sink, s3_client

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> S3Client:
    config = settings()
    return s3_client(config.s3_endpoint, config.s3_access_key, config.s3_secret_key)


def test_a_snapshot_is_stored_under_its_sha256(client: S3Client) -> None:
    payload = f"<persona>{uuid.uuid4()}</persona>".encode()
    snapshot = S3Sink(client, settings().s3_bucket, "evidence_test", "1.0.0").put(
        payload, "getPersona_v2", "text/xml"
    )
    stored = client.get_object(Bucket=settings().s3_bucket, Key=snapshot.blob_key)["Body"].read()
    assert hashlib.sha256(stored).hexdigest() == snapshot.sha256
    assert snapshot.blob_key.endswith(snapshot.sha256)


def test_the_same_bytes_are_written_once(client: S3Client) -> None:
    payload = os.urandom(32)
    sink = S3Sink(client, settings().s3_bucket, "evidence_test", "1.0.0")
    first, second = sink.put(payload, "op", "application/octet-stream"), sink.put(payload, "op", "x")
    versions = client.list_object_versions(Bucket=settings().s3_bucket, Prefix=first.blob_key)
    assert first.blob_key == second.blob_key
    assert len(versions.get("Versions", [])) == 1


def test_stored_evidence_cannot_be_deleted_under_retention(client: S3Client) -> None:
    snapshot = S3Sink(client, settings().s3_bucket, "evidence_test", "1.0.0").put(os.urandom(32), "op", "x")
    head = client.head_object(Bucket=settings().s3_bucket, Key=snapshot.blob_key)
    assert head.get("ObjectLockMode") == "COMPLIANCE"
    with pytest.raises(ClientError):
        client.delete_object(Bucket=settings().s3_bucket, Key=snapshot.blob_key, VersionId=head["VersionId"])


def test_concurrent_writers_of_the_same_bytes_leave_one_version(client: S3Client) -> None:
    payload = os.urandom(32)
    sinks = [S3Sink(client, settings().s3_bucket, "evidence_test", "1.0.0") for _ in range(8)]

    def store(sink: S3Sink) -> str:
        return sink.put(payload, "op", "x").blob_key

    with ThreadPoolExecutor(max_workers=8) as pool:
        keys = set(pool.map(store, sinks))
    (key,) = keys
    assert len(client.list_object_versions(Bucket=settings().s3_bucket, Prefix=key).get("Versions", [])) == 1


def test_an_unreachable_store_is_classified() -> None:
    config = settings()
    unreachable = s3_client("http://127.0.0.1:9", config.s3_access_key, config.s3_secret_key)
    with pytest.raises(EvidenceUnavailableError):
        S3Sink(unreachable, config.s3_bucket, "evidence_test", "1.0.0").put(b"x", "op", "x")
