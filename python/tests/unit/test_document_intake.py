import io
import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from legajo.docpipe import intake
from legajo.docpipe import pdf as pdf_module
from legajo.docpipe.app import create_app
from legajo.docpipe.fake_models import RESPONDERS
from legajo.docpipe.intake import validate
from legajo.llm.fake import FakeProvider
from legajo.llm.replay import MissingRecording, RecordingProvider, ReplayProvider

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


def scan_pdf(*pages: tuple[int, int] | None) -> bytes:
    """A PDF whose pages each show one full-page grey image of the given pixel size, or are blank."""
    pdf = FPDF()
    for size in pages:
        pdf.add_page()
        if size is not None:
            pdf.image(Image.new("L", size, 200 + size[0] % 50), x=0, y=0, w=210, h=297)
    return bytes(pdf.output())


def test_a_blank_page_next_to_a_scan_is_illegible() -> None:
    result = validate(scan_pdf((1300, 1800), None), None, FAKE)
    assert [(e.code, e.page) for e in result.errors] == [("illegible", 2)]


def test_a_scan_must_reach_the_resolution_on_both_axes() -> None:
    [error] = validate(scan_pdf((1300, 20)), None, FAKE).errors
    assert error.code == "illegible"
    assert validate(scan_pdf((1300, 1800)), None, FAKE).status == "accepted"


def test_replay_keys_each_document_by_its_digest(tmp_path: Path) -> None:
    first, second = scan_pdf((1300, 1800)), scan_pdf((1310, 1800))
    validate(first, None, RecordingProvider(FAKE, tmp_path))
    replay = ReplayProvider(tmp_path, "fake")
    assert validate(first, None, replay).status == "accepted"
    with pytest.raises(MissingRecording):
        validate(second, None, replay)


@pytest.mark.parametrize(
    ("confidence", "expected"),
    [
        (1.1, ("unknown", 0.0)),
        (-0.1, ("unknown", 0.0)),
        (True, ("unknown", 0.0)),
        (0.49, ("unknown", 0.49)),
        (0.5, ("dni", 0.5)),
    ],
)
def test_malformed_or_unsure_answers_are_unknown(confidence: object, expected: tuple[str, float]) -> None:
    provider = FakeProvider({"classify": lambda _: {"document_type": "dni", "confidence": confidence}})
    result = validate(pdf_bytes("dni-90000001"), None, provider)
    assert (result.document_type, result.confidence) == expected


def test_the_earliest_title_decides_the_type() -> None:
    estatuto = text_pdf(
        "ESTATUTO SOCIAL. Cláusula de designación de autoridades: el directorio se compone de tres."
    )
    assert validate(estatuto, None, FAKE).document_type == "estatuto"


def test_pages_beyond_the_limit_are_never_read(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise AssertionError("page read")

    monkeypatch.setattr(pdf_module, "_page", fail)
    with pytest.raises(pdf_module.TooManyPages):
        pdf_module.read(pdf_bytes("30799900013-estatuto"), max_pages=1)


@pytest.mark.parametrize("mediabox", [(0, 0, 0, 0), (0, 0, 595, 842)])
def test_odd_page_geometry_never_escapes_validation(mediabox: tuple[int, ...]) -> None:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(scan_pdf((1300, 1800)))))
    writer.pages[0].mediabox = RectangleObject(mediabox)
    buffer = io.BytesIO()
    writer.write(buffer)
    assert validate(buffer.getvalue(), None, FAKE).status in ("accepted", "rejected")


def test_parser_complaints_about_a_damaged_upload_stay_out_of_the_logs(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    damaged = text_pdf("Titular DNI 90000001").replace(b"startxref", b"startxrex")
    caplog.set_level(logging.DEBUG)
    validate(damaged, None, FAKE)
    assert not [r for r in caplog.records if r.name.startswith("pypdf")]
    assert "90000001" not in capfd.readouterr().err


def test_an_oversized_upload_is_refused_without_buffering_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(intake, "MAX_BYTES", 1000)
    client = TestClient(create_app(FAKE))
    response = httpx.Client.post(client, "/documents/validate", content=pdf_bytes("dni-90000002"))
    body = response.json()
    assert (body["status"], body["errors"][0]["code"]) == ("rejected", "too_large")
