import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from legajo.common.dni import DniBarcode
from legajo.contracts.document_extraction import DocumentExtraction, ExtractedField
from legajo.docpipe.app import create_app
from legajo.docpipe.extract import extract
from legajo.docpipe.fake_models import RESPONDERS
from legajo.docpipe.values import fold
from legajo.llm.fake import FakeProvider
from legajo.synth.render import Sheet

SYNTHETIC = Path(__file__).parents[3] / "fixtures" / "synthetic"
FAKE = FakeProvider(RESPONDERS)
AS_OF = date(2026, 12, 1)
TYPES = ("constancia_inscripcion_arca", "dni", "estatuto", "acta_designacion_autoridades")


def cases() -> list[tuple[str, dict[str, Any]]]:
    manifest = json.loads((SYNTHETIC / "manifest.json").read_text())
    labelled = [
        (e["id"], json.loads((SYNTHETIC / "labels" / f"{e['id']}.json").read_text()))
        for e in manifest["documents"]
    ]
    return [
        (d, label) for d, label in labelled if label["document_type"] in TYPES and label.get("legible", True)
    ]


CASES = cases()


def run(data: bytes, document_type: str, provider: FakeProvider = FAKE) -> DocumentExtraction:
    return extract(data, hashlib.sha256(data).hexdigest(), document_type, provider, AS_OF)


def same(field: ExtractedField, expected: Any) -> bool:
    return field.status == "grounded" and fold(str(field.value)) == fold(str(expected))


def text_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


@pytest.mark.parametrize(("doc_id", "label"), CASES, ids=[d for d, _ in CASES])
def test_every_field_is_grounded_and_equals_the_label(doc_id: str, label: dict[str, Any]) -> None:
    result = run((SYNTHETIC / "documents" / f"{doc_id}.pdf").read_bytes(), label["document_type"])
    groups = [(result.fields, label)] + [
        (item, expected)
        for name, items in result.lists.items()
        for item, expected in zip(items, label[name], strict=True)
    ]
    for fields, expected in groups:
        for name, field in fields.items():
            assert same(field, expected[name]), (name, field, expected[name])
            assert field.page is not None
            assert field.start is not None
            assert field.end is not None
            assert field.start < field.end
    assert [f.code for f in result.findings if f.code != "mandate_expired"] == []


def test_an_expired_mandate_is_reported() -> None:
    data = (SYNTHETIC / "documents" / "30799900048-acta.pdf").read_bytes()
    findings = run(data, "acta_designacion_autoridades").findings
    assert [(f.code, f.field) for f in findings] == [
        ("mandate_expired", "officers[0].mandate_end"),
        ("mandate_expired", "officers[1].mandate_end"),
    ]


def answering(fields: dict[str, Any]) -> FakeProvider:
    return FakeProvider({"extract": lambda _: {"fields": fields, "lists": {}}})


def test_a_value_its_quote_does_not_state_is_rejected() -> None:
    data = (SYNTHETIC / "documents" / "30799900013-constancia.pdf").read_bytes()
    provider = answering(
        {
            "legal_name": {
                "value": "PAMPA NORTE S.A.",
                "page": 1,
                "quote": "Denominación: PAMPA SUR LOGISTICA S.R.L.",
            },
            "tax_status": {"value": "ACTIVO", "page": 1, "quote": "Estado de la clave: SUSPENDIDO"},
            "issued_on": {"value": "2026-11-25", "page": 2, "quote": "Fecha de emisión: 25/11/2026"},
        }
    )
    fields = run(data, "constancia_inscripcion_arca", provider).fields
    assert (fields["legal_name"].status, fields["legal_name"].reason, fields["legal_name"].value) == (
        "rejected",
        "not_in_quote",
        None,
    )
    assert (fields["tax_status"].status, fields["tax_status"].reason) == ("rejected", "quote_not_found")
    assert (fields["issued_on"].status, fields["issued_on"].reason) == ("rejected", "invalid_value")
    assert fields["cuit"].status == "absent"


def test_a_cuit_with_a_wrong_check_digit_is_rejected() -> None:
    data = text_pdf("CONSTANCIA DE INSCRIPCIÓN\nCUIT: 30-79990001-4")
    field = run(data, "constancia_inscripcion_arca").fields["cuit"]
    assert (field.status, field.reason) == ("rejected", "invalid_check_digit")


def dni_front(last_name: str, barcode: DniBarcode | None) -> bytes:
    sheet = Sheet("REPÚBLICA ARGENTINA - MERCOSUR\nREGISTRO NACIONAL DE LAS PERSONAS")
    sheet.lines(
        f"Apellido / Surname: {last_name}", "Nombre / Name: JUAN CARLOS", "Documento / Document: 90.000.001"
    )
    if barcode is not None:
        sheet.barcode(barcode.encode())
    return sheet.output()


BARCODE = DniBarcode(
    "00900000014", "PEREYRA", "JUAN CARLOS", "M", "90000001", "A", date(1975, 3, 14), date(2020, 2, 10)
)


def test_a_dni_whose_barcode_disagrees_is_flagged() -> None:
    findings = run(dni_front("PERALTA", BARCODE), "dni").findings
    assert [(f.code, f.field) for f in findings] == [("barcode_mismatch", "last_name")]
    assert run(dni_front("PEREYRA", BARCODE), "dni").findings == []


def test_a_dni_without_a_readable_barcode_is_flagged() -> None:
    assert [f.code for f in run(dni_front("PEREYRA", None), "dni").findings] == ["barcode_unreadable"]


def test_a_capital_that_is_not_shares_times_par_value_is_flagged() -> None:
    text = (
        "ESTATUTO SOCIAL. El capital social es de $ 2.000, representado por 10 acciones de valor nominal "
        "$ 10 cada una."
    )
    assert [f.code for f in run(text_pdf(text), "estatuto").findings] == ["capital_mismatch"]


def test_a_mandate_ending_before_it_starts_is_flagged() -> None:
    text = (
        "ACTA DE DESIGNACIÓN DE AUTORIDADES\n"
        "PRESIDENTE: ANA BELEN QUIROGA, DNI 90.000.006, mandato del 28/04/2028 al 28/04/2027."
    )
    codes = [f.code for f in run(text_pdf(text), "acta_designacion_autoridades").findings]
    assert codes == ["mandate_order"]


def test_the_service_extracts_and_refuses_what_intake_rejects() -> None:
    client = TestClient(create_app(FAKE))
    document = (SYNTHETIC / "documents" / "30799900021-estatuto.pdf").read_bytes()
    response = httpx.Client.post(
        client, "/documents/extract", params={"document_type": "estatuto"}, content=document
    )
    assert response.status_code == 200
    assert response.json()["fields"]["capital_amount"]["value"] == 12_000_000
    scan = (SYNTHETIC / "documents" / "30799900013-estatuto-scan.pdf").read_bytes()
    refused = httpx.Client.post(
        client, "/documents/extract", params={"document_type": "estatuto"}, content=scan
    )
    assert refused.status_code == 422
    assert refused.json()["errors"][0]["code"] == "illegible"
