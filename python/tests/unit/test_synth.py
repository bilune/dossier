import io
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
import zxingcpp
from PIL import Image
from pypdf import PdfReader

from dossier.common import cuit
from dossier.common.dni import DniBarcode
from dossier.synth import generate as synth

COMMITTED = synth.DEFAULT_OUTPUT
COMPANY_CUIT = re.compile(r"307999[0-9]{5}")
PERSON_CUIL = re.compile(r"2[037]900000[0-9]{3}")
DNI = re.compile(r"900000[0-9]{2}")
NOT_IDENTIFIERS = {"procedure_number"}


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("synthetic")
    synth.generate(output)
    return output


def labels(root: Path) -> Iterator[dict[str, Any]]:
    for path in sorted((root / "labels").glob("*.json")):
        yield json.loads(path.read_text())


def identifiers(value: Any, key: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for k, v in value.items():  # pyright: ignore[reportUnknownVariableType]
            yield from identifiers(v, str(k))  # pyright: ignore[reportUnknownArgumentType]
    elif isinstance(value, list):
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            yield from identifiers(item, key)
    elif isinstance(value, str) and value.isdigit() and len(value) in (8, 11) and key not in NOT_IDENTIFIERS:
        yield key, value


def test_generation_is_deterministic_and_matches_the_committed_fixtures(
    generated: Path, tmp_path: Path
) -> None:
    again = synth.generate(tmp_path / "again")
    manifest = (generated / "manifest.json").read_text()
    assert json.loads(manifest) == again
    assert manifest == (COMMITTED / "manifest.json").read_text(), "fixtures are stale: run make synth"


def test_every_identifier_is_valid_and_synthetic(generated: Path) -> None:
    seen = 0
    for label in labels(generated):
        for _, value in identifiers(label):
            if len(value) == 11:
                assert cuit.is_valid(value), value
                assert COMPANY_CUIT.fullmatch(value) or PERSON_CUIL.fullmatch(value), value
            else:
                assert DNI.fullmatch(value), value
            seen += 1
    assert seen > 30


def test_dni_barcodes_decode_to_the_label_values(generated: Path) -> None:
    dnis = [label for label in labels(generated) if label["document_type"] == "dni"]
    assert len(dnis) == 7
    for label in dnis:
        page = PdfReader(generated / "documents" / f"dni-{label['document_number']}.pdf").pages[0]
        [image] = page.images
        [result] = zxingcpp.read_barcodes(cast(Image.Image, image.image))  # pyright: ignore[reportUnknownMemberType]
        assert result.format == zxingcpp.BarcodeFormat.PDF417
        barcode = DniBarcode.decode(result.text)
        assert barcode is not None
        decoded = {k: str(v) if k in ("birth_date", "issued_on") else v for k, v in vars(barcode).items()}
        assert decoded == {k: label[k] for k in decoded}


def test_text_layers_hold_the_label_values(generated: Path) -> None:
    label = json.loads((generated / "labels" / "30799900021-registro.json").read_text())
    pdf = (generated / "documents" / "30799900021-registro.pdf").read_bytes()
    text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
    assert all(holder["name"] in text for holder in label["holders"])


def test_unreadable_scan_has_no_text_layer(generated: Path) -> None:
    reader = PdfReader(generated / "documents" / "30799900013-estatuto-scan.pdf")
    assert reader.pages[0].extract_text().strip() == ""


SCENARIO = """scenarios:
  - name: broken
    description: a scenario under test
    company: "{company}"
    applicant_dni: "{dni}"
    documents: [{document}]
    inject: []
    findings: []
"""


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"document": "missing-doc"}, "broken cites unknown document missing-doc"),
        ({"company": "30712345671"}, "broken names unknown company 30712345671"),
        ({"dni": "28123456"}, "broken has a non-synthetic DNI 28123456"),
    ],
)
def test_an_inconsistent_scenario_fails(
    fields: dict[str, str], error: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = {"company": "30799900013", "dni": "90000001", "document": "dni-90000001"} | fields
    scenarios = tmp_path / "scenarios.yaml"
    scenarios.write_text(SCENARIO.format(**values))
    monkeypatch.setattr(synth, "SCENARIOS", scenarios)
    with pytest.raises(synth.InvalidScenario, match=error):
        synth.generate(tmp_path / "out")


def test_a_scenario_missing_a_field_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scenarios = tmp_path / "scenarios.yaml"
    scenarios.write_text("scenarios:\n  - name: broken\n    documents: [dni-90000001]\n")
    monkeypatch.setattr(synth, "SCENARIOS", scenarios)
    with pytest.raises(synth.InvalidScenario, match="applicant_dni"):
        synth.generate(tmp_path / "out")


def test_generation_refuses_a_directory_that_is_not_a_dataset(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("keep me")
    with pytest.raises(synth.UnsafeOutput):
        synth.generate(tmp_path)
    assert (tmp_path / "notes.txt").read_text() == "keep me"


def test_committed_files_match_the_committed_manifest() -> None:
    manifest = json.loads((COMMITTED / "manifest.json").read_text())
    expected = {f"documents/{e['id']}.pdf": e["pdf_sha256"] for e in manifest["documents"]} | {
        f"labels/{e['id']}.json": e["label_sha256"] for e in manifest["documents"]
    }
    committed = {
        str(path.relative_to(COMMITTED)): synth.sha256(path.read_bytes())
        for path in COMMITTED.glob("*/*")
        if path.is_file()
    }
    assert committed == expected


def test_a_failed_generation_keeps_the_previous_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out"
    synth.generate(output)
    before = (output / "manifest.json").read_text()
    broken = tmp_path / "scenarios.yaml"
    broken.write_text(SCENARIO.format(company="30799900013", dni="90000001", document="missing-doc"))
    monkeypatch.setattr(synth, "SCENARIOS", broken)
    with pytest.raises(synth.InvalidScenario):
        synth.generate(output)
    assert (output / "manifest.json").read_text() == before
    monkeypatch.undo()
    synth.generate(output)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out", "scenarios.yaml"]


def test_generation_refuses_a_foreign_manifest(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{}")
    (tmp_path / "documents").mkdir()
    (tmp_path / "documents" / "keep.txt").write_text("keep me")
    with pytest.raises(synth.UnsafeOutput):
        synth.generate(tmp_path)
    assert (tmp_path / "documents" / "keep.txt").exists()


def test_generation_refuses_a_symbolic_link(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    with pytest.raises(synth.UnsafeOutput):
        synth.generate(tmp_path / "link")


@pytest.mark.parametrize(
    "injection",
    [
        "{service: constancia, failure: unavailable, count: 0}",
        "{service: constancia, failure: unavailable, seconds: -1}",
        "{service: constancia, failure: unavailable, seconds: .inf}",
    ],
)
def test_an_injection_the_simulator_would_refuse_fails(
    injection: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenarios = tmp_path / "scenarios.yaml"
    text = SCENARIO.format(company="30799900013", dni="90000001", document="dni-90000001")
    scenarios.write_text(text.replace("inject: []", f"inject: [{injection}]"))
    monkeypatch.setattr(synth, "SCENARIOS", scenarios)
    with pytest.raises(synth.InvalidScenario):
        synth.generate(tmp_path / "out")
