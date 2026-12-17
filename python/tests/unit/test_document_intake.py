import hashlib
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

from dossier.docpipe import intake
from dossier.docpipe import pdf as pdf_module
from dossier.docpipe.app import create_app
from dossier.docpipe.fake_models import RESPONDERS
from dossier.docpipe.intake import validate
from dossier.llm.fake import FakeProvider
from dossier.llm.replay import MissingRecording, RecordingProvider, ReplayProvider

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


class Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def test_parser_complaints_about_a_damaged_upload_stay_out_of_the_logs(
    capfd: pytest.CaptureFixture[str],
) -> None:
    # A wrong cross-reference offset makes pypdf log a complaint while it still reads the file.
    text = "Constancia de inscripción del titular con DNI 90000001 emitida hoy"
    damaged = text_pdf(text).replace(b"startxref\n", b"startxref\n9")
    root, collect = logging.getLogger(), Collect()
    root.addHandler(collect)
    try:
        assert validate(damaged, None, FAKE).status == "accepted"
    finally:
        root.removeHandler(collect)
    assert collect.records == []
    assert capfd.readouterr().err == ""


@pytest.mark.parametrize(
    ("upload", "codes"),
    [
        (pdf_bytes("dni-90000002"), ["too_large"]),
        (b"GIF89a" + bytes(3000), ["unsupported_type", "too_large"]),
    ],
)
def test_an_oversized_upload_is_refused_without_buffering_it(
    upload: bytes, codes: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(intake, "MAX_BYTES", 1000)
    buffered: list[int] = []
    real_oversized = intake.oversized

    def spy(sha256: str, head: bytes, declared_type: str | None) -> object:
        buffered.append(len(head))
        return real_oversized(sha256, head, declared_type)

    monkeypatch.setattr(intake, "oversized", spy)
    client = TestClient(create_app(FAKE))
    body = httpx.Client.post(client, "/documents/validate", content=upload).json()
    assert (body["status"], [e["code"] for e in body["errors"]]) == ("rejected", codes)
    assert body["sha256"] == hashlib.sha256(upload).hexdigest()
    assert buffered == [1001]


def raw_pdf(page: str, content: bytes, *objects: bytes) -> bytes:
    """A one-page PDF from raw objects: 1 catalog, 2 pages, 3 the page (`page` adds keys), 4 its
    content stream, then `objects` from 5 on."""
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R {page} >>".encode(),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        *objects,
    ]
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(bodies) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(bodies) + 1, xref)
    return bytes(out)


def image_object(width: int, height: int, data: bytes) -> bytes:
    header = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray " % (
        width,
        height,
    )
    return header + b"/BitsPerComponent 8 /Length %d >>\nstream\n%s\nendstream" % (len(data), data)


FULL_PAGE = b"q 595 0 0 842 0 0 cm "


def test_a_logo_does_not_vouch_for_an_unreadable_scan() -> None:
    pdf = FPDF()
    pdf.add_page()
    pdf.image(Image.new("L", (180, 250), 210), x=0, y=0, w=210, h=297)
    pdf.image(Image.new("L", (150, 150), 90), x=10, y=10, w=10, h=10)
    assert [e.code for e in validate(bytes(pdf.output()), None, FAKE).errors] == ["illegible"]


def test_scans_inside_forms_and_inline_images_count() -> None:
    form = (
        b"<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] /Resources << /XObject << /Im1 6 0 R >> >> "
        b"/Length 8 >>\nstream\n/Im1 Do\nendstream"
    )
    nested = raw_pdf(
        "/Resources << /XObject << /Fm1 5 0 R >> >>",
        FULL_PAGE + b"/Fm1 Do Q",
        form,
        image_object(1300, 1800, b"pixels"),
    )
    inline = raw_pdf("", FULL_PAGE + b"BI /W 1300 /H 1800 /BPC 8 /CS /G ID pixels EI Q")
    assert validate(nested, None, FAKE).status == "accepted"
    assert validate(inline, None, FAKE).status == "accepted"


def test_an_image_without_data_is_no_scan() -> None:
    empty = raw_pdf(
        "/Resources << /XObject << /Im1 5 0 R >> >>", FULL_PAGE + b"/Im1 Do Q", image_object(1300, 1800, b"")
    )
    assert [e.code for e in validate(empty, None, FAKE).errors] == ["illegible"]


def test_the_page_user_unit_scales_the_resolution() -> None:
    scaled = raw_pdf(
        "/UserUnit 2 /Resources << /XObject << /Im1 5 0 R >> >>",
        b"q 297.5 0 0 421 0 0 cm /Im1 Do Q",
        image_object(650, 900, b"pixels"),
    ).replace(b"/MediaBox [0 0 595 842]", b"/MediaBox [0 0 297.5 421]")
    [error] = validate(scaled, None, FAKE).errors
    assert (error.code, "77 dpi" in error.message) == ("illegible", True)
