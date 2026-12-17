import hashlib
import io
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
import zxingcpp
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image
from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, StreamObject

from dossier.common.dni import DniBarcode
from dossier.contracts.document_extraction import DocumentExtraction, ExtractedField
from dossier.docpipe.app import create_app
from dossier.docpipe.barcode import read_dni_barcode
from dossier.docpipe.extract import extract
from dossier.docpipe.fake_models import RESPONDERS
from dossier.docpipe.intake import readable
from dossier.docpipe.schemas import SCHEMAS
from dossier.docpipe.values import fold, integers, supports
from dossier.evals.score import labelled_items
from dossier.llm.fake import FakeProvider
from dossier.synth.render import Sheet

SYNTHETIC = Path(__file__).parents[3] / "fixtures" / "synthetic"
FAKE = FakeProvider(RESPONDERS)
AS_OF = date(2026, 12, 1)
# Findings the synthetic documents carry by design, as of AS_OF.
EXPECTED_FINDINGS = {
    "30799900048-acta": ["mandate_expired", "mandate_expired"],
    "30799900048-registro": ["shareholding_gap"],
    "30799900021-poder": ["poder_expired"],
}


def cases() -> list[tuple[str, dict[str, Any]]]:
    manifest = json.loads((SYNTHETIC / "manifest.json").read_text())
    labelled = [
        (e["id"], json.loads((SYNTHETIC / "labels" / f"{e['id']}.json").read_text()))
        for e in manifest["documents"]
    ]
    return [
        (d, label)
        for d, label in labelled
        if label["document_type"] in SCHEMAS and label.get("legible", True)
    ]


CASES = cases()


def run(data: bytes, document_type: str, provider: FakeProvider = FAKE) -> DocumentExtraction:
    return extract(readable(data), data, hashlib.sha256(data).hexdigest(), document_type, provider, AS_OF)


def same(field: ExtractedField, expected: Any) -> bool:
    if expected is None:
        return field.status == "absent"
    return field.status == "grounded" and fold(str(field.value)) == fold(str(expected))


def invariant_holds(field: ExtractedField) -> bool:
    """Grounded fields carry a value and a span; absent and rejected ones carry neither, and only
    rejected ones a reason."""
    span = (field.page, field.start, field.end)
    if field.status == "grounded":
        return field.value is not None and None not in span and field.reason is None
    no_value = field.value is None and field.start is None and field.end is None
    return no_value and (field.reason is not None) == (field.status == "rejected")


def text_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


@pytest.mark.parametrize(("doc_id", "label"), CASES, ids=[d for d, _ in CASES])
def test_every_field_is_grounded_and_equals_the_label(doc_id: str, label: dict[str, Any]) -> None:
    result = run((SYNTHETIC / "documents" / f"{doc_id}.pdf").read_bytes(), label["document_type"])
    schema = SCHEMAS[label["document_type"]]
    groups = [(result.fields, label)] + [
        (item, expected)
        for name, items in result.lists.items()
        for item, expected in zip(items, labelled_items(label, name, schema.lists[name]), strict=True)
    ]
    for fields, expected in groups:
        for name, field in fields.items():
            assert same(field, expected[name]), (name, field, expected[name])
            if field.status == "grounded":
                assert field.page is not None
                assert field.start is not None
                assert field.end is not None
                assert field.start < field.end
    assert [f.code for f in result.findings] == EXPECTED_FINDINGS.get(doc_id, [])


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
    assert all(invariant_holds(f) for f in fields.values())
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


def test_page_texts_are_what_spans_point_into() -> None:
    client = TestClient(create_app(FAKE))
    document = (SYNTHETIC / "documents" / "30799900021-estatuto.pdf").read_bytes()
    pages = httpx.Client.post(client, "/documents/pages", content=document).json()["pages"]
    field = run(document, "estatuto").fields["legal_name"]
    assert field.page is not None
    assert field.start is not None
    assert field.end is not None
    text = next(p["text"] for p in pages if p["number"] == field.page)
    assert fold(str(field.value)) in fold(text[field.start : field.end])
    refused = httpx.Client.post(client, "/documents/pages", content=b"not a pdf")
    assert refused.status_code == 422


def rewritten(data: bytes, change: Callable[[PageObject], None]) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    change(writer.pages[0])
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_a_barcode_the_page_never_paints_is_not_read() -> None:
    def unpaint(page: PageObject) -> None:
        contents = cast(StreamObject, page.get_contents())
        contents.set_data(contents.get_data().replace(b"/I1 Do", b""))
        page.replace_contents(cast(Any, contents))

    hidden = rewritten(dni_front("PEREYRA", BARCODE), unpaint)
    assert [f.code for f in run(hidden, "dni").findings] == ["barcode_unreadable"]


def test_a_barcode_image_that_cannot_be_decoded_is_unreadable() -> None:
    def corrupt(page: PageObject) -> None:
        resources = cast(DictionaryObject, page["/Resources"])
        image = cast(StreamObject, cast(DictionaryObject, resources["/XObject"])["/I1"].get_object())
        image.set_data(b"truncated")

    broken = rewritten(dni_front("PEREYRA", BARCODE), corrupt)
    assert [f.code for f in run(broken, "dni").findings] == ["barcode_unreadable"]


def test_text_and_identifiers_ground_only_as_whole_tokens() -> None:
    constancia = (SYNTHETIC / "documents" / "30799900048-constancia.pdf").read_bytes()
    status = {"value": "ACTIVO", "page": 1, "quote": "Estado de la clave: INACTIVO"}
    clipped = {"value": "ACTIVO", "page": 1, "quote": "ACTIVO"}
    for answer, reason in ((status, "not_in_quote"), (clipped, "quote_not_found")):
        field = run(constancia, "constancia_inscripcion_arca", answering({"tax_status": answer})).fields[
            "tax_status"
        ]
        assert (field.status, field.reason) == ("rejected", reason)
    acta = (SYNTHETIC / "documents" / "30799900013-acta.pdf").read_bytes()
    quote = "SOCIO GERENTE: JUAN CARLOS PEREYRA, DNI 90.000.001, mandato del 10/05/2024 al 10/05/2027."
    for dni in ("10052024", "9000000"):
        provider = FakeProvider(
            {
                "extract": lambda _, d=dni: {
                    "fields": {},
                    "lists": {"officers": [{"dni": {"value": d, "page": 1, "quote": quote}}]},
                }
            }
        )
        [officer] = run(acta, "acta_designacion_autoridades", provider).lists["officers"]
        assert (officer["dni"].status, officer["dni"].reason) == ("rejected", "not_in_quote")


def test_a_fractional_amount_is_not_read_as_an_integer() -> None:
    text = (
        "ESTATUTO SOCIAL. El capital social es de $ 2.000,50, representado por 200 acciones de valor nominal "
        "$ 10 cada una."
    )
    fields = run(text_pdf(text), "estatuto").fields
    assert fields["capital_amount"].status == "absent"
    clipped = answering({"capital_amount": {"value": 2000, "page": 1, "quote": "$ 2.000"}})
    assert run(text_pdf(text), "estatuto", clipped).fields["capital_amount"].reason == "quote_not_found"


def test_every_schema_field_is_answered_and_its_span_states_the_value() -> None:
    for doc_id, label in CASES:
        data = (SYNTHETIC / "documents" / f"{doc_id}.pdf").read_bytes()
        document = readable(data)
        result = run(data, label["document_type"])
        schema = SCHEMAS[label["document_type"]]
        assert set(result.fields) == set(schema.fields)
        assert set(result.lists) == set(schema.lists)
        groups = [(result.fields, schema.fields)] + [
            (item, schema.lists[name]) for name, items in result.lists.items() for item in items
        ]
        for fields, kinds in groups:
            for name, field in fields.items():
                assert invariant_holds(field)
                if field.status != "grounded":
                    continue
                page = document.pages[cast(int, field.page) - 1].text
                evidence = page[cast(int, field.start) : cast(int, field.end)]
                assert supports(kinds[name], cast(str | int, field.value), evidence), (doc_id, name)


def test_an_unknown_type_is_refused() -> None:
    app = create_app(FAKE)
    client = TestClient(app)
    document = (SYNTHETIC / "documents" / "30799900013-registro.pdf").read_bytes()
    response = httpx.Client.post(
        client, "/documents/extract", params={"document_type": "factura"}, content=document
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "document_type"]
    rejected = app.openapi()["paths"]["/documents/extract"]["post"]["responses"]["422"]
    schemas = rejected["content"]["application/json"]["schema"]["oneOf"]
    components = app.openapi()["components"]["schemas"]
    assert all(s["$ref"].rsplit("/", 1)[1] in components for s in schemas)


def barcode_pixels() -> tuple[int, int, bytes]:
    image = zxingcpp.create_barcode(BARCODE.encode(), zxingcpp.BarcodeFormat.PDF417).to_image(scale=3)  # pyright: ignore[reportUnknownMemberType]
    gray = Image.fromarray(image).convert("L")
    return gray.width, gray.height, gray.tobytes().hex().upper().encode() + b">"


def raw_pdf(resources: bytes, content: bytes, *objects: bytes) -> bytes:
    """A one-page PDF: 1 catalog, 2 pages, 3 the page with `resources`, 4 its content, `objects` from 5."""
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources %s >>" % resources,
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


def test_an_inline_barcode_is_read() -> None:
    width, height, hex_data = barcode_pixels()
    inline = b"q 400 0 0 120 50 500 cm BI /W %d /H %d /CS /G /BPC 8 /F /AHx ID %s EI Q" % (
        width,
        height,
        hex_data,
    )
    assert read_dni_barcode(raw_pdf(b"<< >>", inline)) == BARCODE


def test_a_barcode_drawn_by_a_form_without_resources_is_read() -> None:
    width, height, hex_data = barcode_pixels()
    image = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray " % (
        width,
        height,
    )
    image += b"/BitsPerComponent 8 /Filter /ASCIIHexDecode /Length %d >>\nstream\n%s\nendstream" % (
        len(hex_data),
        hex_data,
    )
    form = b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Length 30 >>\nstream\n"
    form += b"q 400 0 0 120 50 500 cm /I1 Do Q\nendstream"
    document = raw_pdf(b"<< /XObject << /F1 5 0 R /I1 6 0 R >> >>", b"/F1 Do", form, image)
    assert read_dni_barcode(document) == BARCODE


def test_amounts_in_other_notations_are_not_read() -> None:
    text = (
        "ESTATUTO SOCIAL. El capital social es de $ 1234.56, representado por 10 acciones de valor nominal "
        "$ 10 cada una."
    )
    assert run(text_pdf(text), "estatuto").fields["capital_amount"].status == "absent"
    assert integers("$ 1234.56 y $ 2.000,50") == []


def test_a_malformed_answer_is_rejected_not_raised() -> None:
    data = (SYNTHETIC / "documents" / "30799900021-estatuto.pdf").read_bytes()
    answer: dict[str, Any] = {"legal_form": {"value": [], "page": 1, "quote": "S.A."}}
    field = run(data, "estatuto", answering(answer)).fields["legal_form"]
    assert (field.status, field.reason) == ("rejected", "invalid_value")


def register(shares: str, percentage: str, holder_id: str = "DNI 90.000.005") -> bytes:
    return text_pdf(
        "REGISTRO DE ACCIONES - LITORAL SERVICIOS S.A.\nTotal de acciones emitidas: 30.000.\n"
        f"ROBERTO DANIEL SOSA - {holder_id} - ORDINARIAS - {shares} acciones - {percentage} %"
    )


@pytest.mark.parametrize(
    ("shares", "percentage"), [("27.000", "90,00"), ("30.000", "90,00"), ("27.000", "100,00")]
)
def test_holdings_that_miss_shares_or_percent_are_flagged(shares: str, percentage: str) -> None:
    findings = run(register(shares, percentage), "registro_acciones").findings
    assert [(f.code, f.field) for f in findings] == [("shareholding_gap", "holders")]


def test_complete_holdings_are_not_flagged() -> None:
    assert run(register("30.000", "100,00"), "registro_acciones").findings == []


def test_a_percentage_is_read_only_where_a_percent_sign_follows() -> None:
    data = register("100", "90,00")
    quote = "ROBERTO DANIEL SOSA - DNI 90.000.005 - ORDINARIAS - 100 acciones - 90,00 %"
    claimed = {"percentage": {"value": 100, "page": 1, "quote": quote}}
    provider = FakeProvider({"extract": lambda _: {"fields": {}, "lists": {"holders": [claimed]}}})
    [holder] = run(data, "registro_acciones", provider).lists["holders"]
    assert (holder["percentage"].status, holder["percentage"].reason) == ("rejected", "not_in_quote")


def test_a_corporate_holder_cuit_is_check_digit_validated() -> None:
    [holder] = run(register("30.000", "100,00", "CUIT 30-79990001-4"), "registro_acciones").lists["holders"]
    assert (holder["id"].status, holder["id"].reason) == ("rejected", "invalid_check_digit")
    [valid] = run(register("30.000", "100,00", "CUIT 30-79990001-3"), "registro_acciones").lists["holders"]
    assert valid["id"].status == "grounded"
    [person] = run(register("30.000", "100,00"), "registro_acciones").lists["holders"]
    assert person["id"].status == "grounded"


def poder_with_powers(powers: str) -> bytes:
    text = poder_text("El presente poder se otorga por tiempo indeterminado.")
    return text_pdf(text.replace("actos de disposición; poder general amplio", powers))


@pytest.mark.parametrize(
    ("powers", "granted"),
    [
        ("actos de administración; se excluyen actos de disposición", ["administracion"]),
        ("actos de administración; se excluyen\nactos de disposición", ["administracion"]),
        ("actos de administración; se excluyen: actos de disposición", ["administracion"]),
        ("actos de administración, excepto actos de disposición", ["administracion"]),
        ("actos de disposición sin limitación", ["disposicion"]),
        ("actos de disposición y actos de administración", ["disposicion", "administracion"]),
    ],
)
def test_only_granted_powers_are_read(powers: str, granted: list[str]) -> None:
    assert [p["power"].value for p in run(poder_with_powers(powers), "poder").lists["powers"]] == granted


@pytest.mark.parametrize("quote", ["se excluyen actos de disposición", "actos de disposición", "disposición"])
def test_an_excluded_power_is_never_grounded(quote: str) -> None:
    data = poder_with_powers("actos de administración; se excluyen\nactos de disposición")
    claimed = {"power": {"value": "disposicion", "page": 1, "quote": quote}}
    provider = FakeProvider({"extract": lambda _: {"fields": {}, "lists": {"powers": [claimed]}}})
    [power] = run(data, "poder", provider).lists["powers"]
    assert power["power"].status == "rejected"


def test_holdings_that_cannot_be_read_are_flagged() -> None:
    text = "REGISTRO DE ACCIONES - LITORAL SERVICIOS S.A.\nTotal de acciones emitidas: 30.000."
    assert [f.code for f in run(text_pdf(text), "registro_acciones").findings] == ["shareholding_gap"]


def poder_text(validity: str) -> str:
    return (
        "ESCRITURA DE PODER GENERAL\nFecha: 02/06/2025\nEscribano: JORGE ALBERTO PAZ\n"
        "Otorgante: RIO CLARO ALIMENTOS S.A., CUIT 30-79990002-1, representada por ANA BELEN QUIROGA, "
        "DNI 90.000.006.\nApoderados: LUCIA FERNANDA IBARRA, DNI 90.000.004, PABLO MARTIN ROLDAN, "
        "DNI 90.000.007. Actuación: conjunta.\nFacultades: actos de disposición; poder general amplio.\n"
        f"{validity}"
    )


def test_a_poder_is_expired_relative_to_the_reference_date() -> None:
    data = text_pdf(poder_text("El presente poder tendrá vigencia hasta el 30/11/2026."))
    assert [f.code for f in run(data, "poder").findings] == ["poder_expired"]
    still_valid = extract(readable(data), data, "0" * 64, "poder", FAKE, date(2026, 11, 30))
    assert still_valid.findings == []


def test_an_indefinite_poder_has_no_validity_and_never_expires() -> None:
    result = run(text_pdf(poder_text("El presente poder se otorga por tiempo indeterminado.")), "poder")
    assert result.fields["valid_until"].status == "absent"
    assert result.findings == []
    assert [a["dni"].value for a in result.lists["attorneys"]] == ["90000004", "90000007"]
    assert [p["power"].value for p in result.lists["powers"]] == ["disposicion", "general_amplio"]
    assert result.fields["acting"].value == "conjunta"


def test_a_power_its_quote_does_not_grant_is_rejected() -> None:
    data = (SYNTHETIC / "documents" / "30799900021-poder.pdf").read_bytes()
    claimed = {
        "power": {"value": "disposicion", "page": 1, "quote": "Facultades: abrir y operar cuentas bancarias."}
    }
    provider = FakeProvider({"extract": lambda _: {"fields": {}, "lists": {"powers": [claimed]}}})
    [power] = run(data, "poder", provider).lists["powers"]
    assert (power["power"].status, power["power"].reason) == ("rejected", "not_in_quote")
