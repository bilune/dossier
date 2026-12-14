import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from pypdf import PdfReader, PdfWriter

from legajo.docpipe.app import create_app
from legajo.docpipe.fake_models import RESPONDERS
from legajo.docpipe.intake import validate
from legajo.llm.fake import FakeProvider
from legajo.llm.replay import RecordingProvider, ReplayProvider

SYNTHETIC = Path(__file__).parents[3] / "fixtures" / "synthetic"
FAKE = FakeProvider(RESPONDERS)


def synthetic() -> list[tuple[str, dict[str, Any]]]:
    manifest = json.loads((SYNTHETIC / "manifest.json").read_text())
    return [
        (e["id"], json.loads((SYNTHETIC / "labels" / f"{e['id']}.json").read_text()))
        for e in manifest["documents"]
    ]


LEGIBLE = [(doc_id, label) for doc_id, label in synthetic() if label.get("legible", True)]


def pdf_bytes(doc_id: str) -> bytes:
    return (SYNTHETIC / "documents" / f"{doc_id}.pdf").read_bytes()


def text_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


@pytest.mark.parametrize(("doc_id", "label"), LEGIBLE, ids=[d for d, _ in LEGIBLE])
def test_each_synthetic_document_is_accepted_as_its_type(doc_id: str, label: dict[str, Any]) -> None:
    result = validate(pdf_bytes(doc_id), label["document_type"], FAKE)
    assert result.status == "accepted"
    assert result.document_type == label["document_type"]
    assert result.warnings == []


def test_replay_classifies_like_the_recorded_run(tmp_path: Path) -> None:
    recorded = [validate(pdf_bytes(d), None, RecordingProvider(FAKE, tmp_path)) for d, _ in LEGIBLE]
    replayed = [validate(pdf_bytes(d), None, ReplayProvider(tmp_path, "fake")) for d, _ in LEGIBLE]
    assert [r.document_type for r in replayed] == [r.document_type for r in recorded]
    assert [r.document_type for r in replayed] == [label["document_type"] for _, label in LEGIBLE]


def test_an_unreadable_scan_gets_an_actionable_error() -> None:
    result = validate(pdf_bytes("30799900013-estatuto-scan"), "estatuto", FAKE)
    assert result.status == "rejected"
    [error] = result.errors
    assert (error.code, error.page) == ("illegible", 1)
    assert "22 dpi" in error.message
    assert "at least 150 dpi" in error.message


def test_a_file_that_is_not_a_pdf_is_rejected() -> None:
    [error] = validate(b"\x89PNG\r\n\x1a\n...", None, FAKE).errors
    assert error.code == "unsupported_type"


def test_a_damaged_pdf_is_rejected() -> None:
    [error] = validate(b"%PDF-1.7\nnot really a pdf", None, FAKE).errors
    assert error.code == "unreadable"


def test_an_encrypted_pdf_is_rejected() -> None:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf_bytes("dni-90000001"))))
    writer.encrypt("secret")
    buffer = io.BytesIO()
    writer.write(buffer)
    [error] = validate(buffer.getvalue(), None, FAKE).errors
    assert error.code == "encrypted"


def test_a_declared_type_that_differs_is_a_warning() -> None:
    result = validate(pdf_bytes("30799900021-acta"), "poder", FAKE)
    assert result.status == "accepted"
    assert result.document_type == "acta_designacion_autoridades"
    assert [w.code for w in result.warnings] == ["type_mismatch"]


def test_an_unrecognized_document_is_unknown() -> None:
    result = validate(
        text_pdf("FACTURA B. Detalle de servicios prestados durante el mes de noviembre."), None, FAKE
    )
    assert (result.status, result.document_type) == ("accepted", "unknown")
    assert [w.code for w in result.warnings] == ["unclassified"]


def test_an_answer_outside_the_vocabulary_is_unknown() -> None:
    provider = FakeProvider({"classify": lambda _: {"document_type": "factura", "confidence": 0.99}})
    assert validate(pdf_bytes("dni-90000001"), None, provider).document_type == "unknown"


def test_the_service_validates_an_upload() -> None:
    client = TestClient(create_app(FAKE))
    response = httpx.Client.post(
        client,
        "/documents/validate",
        params={"declared_type": "dni"},
        content=pdf_bytes("dni-90000002"),
        headers={"content-type": "application/pdf"},
    )
    assert response.status_code == 200
    assert response.json()["document_type"] == "dni"
    unknown_declared = httpx.Client.post(
        client, "/documents/validate", params={"declared_type": "factura"}, content=b"%PDF-"
    )
    assert unknown_declared.status_code == 422
