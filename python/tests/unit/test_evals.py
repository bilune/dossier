import json
from pathlib import Path
from typing import Any

import pytest

from dossier.common.settings import Settings
from dossier.docpipe.fake_models import RESPONDERS
from dossier.docpipe.fake_models import extract as read_fields
from dossier.evals import run
from dossier.evals.run import Breach, UnscoredDocument, breaches, evaluate, load_thresholds, table
from dossier.evals.score import FieldScore, Scores, matches
from dossier.llm.fake import FakeProvider
from dossier.llm.provider import Prompt
from dossier.llm.replay import RecordingProvider, ReplayProvider

SYNTHETIC = Path(__file__).parents[3] / "fixtures" / "synthetic"
THRESHOLDS = {"default": {"min_accuracy": 0.98, "max_omission_rate": 0.02}, "fields": {}}


def tampered(change: Any) -> FakeProvider:
    """The fake models with one document type's answers altered."""

    def responder(prompt: Prompt) -> dict[str, Any]:
        answer = read_fields(prompt)
        change(prompt.input["document_type"], answer)
        return answer

    return FakeProvider(RESPONDERS | {"extract": responder})


def test_the_fake_models_meet_the_committed_thresholds() -> None:
    scores, documents = evaluate(FakeProvider(RESPONDERS))
    assert documents == 30
    assert breaches(scores, load_thresholds()) == []
    assert all(s.accuracy == 1.0 and s.fabricated == 0 for s in scores.by_field.values())
    assert ("registro_acciones", "holders.percentage") in scores.by_field


def test_a_wrong_grounded_value_is_a_fabrication_and_breaches() -> None:
    def wrong_count(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "estatuto":
            answer["fields"]["mandate_years"] |= {"value": 99, "quote": "dura 99 ejercicios"}

    def wrong_name(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "constancia_inscripcion_arca":
            legal_name = answer["fields"]["legal_name"]
            legal_name["value"] = legal_name["value"].split()[0]

    scores, _ = evaluate(tampered(wrong_name))
    name = scores.by_field[("constancia_inscripcion_arca", "legal_name")]
    assert (name.fabricated, name.correct, name.omitted) == (5, 0, 0)
    assert Breach("constancia_inscripcion_arca", "legal_name", "5 fabricated (allowed 0)") in breaches(
        scores, THRESHOLDS
    )
    rejected, _ = evaluate(tampered(wrong_count))
    count = rejected.by_field[("estatuto", "mandate_years")]
    assert (count.rejected, count.omitted, count.fabricated) == (5, 5, 0)


def test_a_dropped_field_or_list_item_is_an_omission() -> None:
    def drop(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "dni":
            del answer["fields"]["sex"]
        if document_type == "registro_acciones":
            answer["lists"]["holders"] = answer["lists"]["holders"][:-1]

    scores, _ = evaluate(tampered(drop))
    sex = scores.by_field[("dni", "sex")]
    assert (sex.omitted, sex.omission_rate, sex.accuracy) == (7, 1.0, 0.0)
    shares = scores.by_field[("registro_acciones", "holders.shares")]
    assert (shares.total, shares.omitted) == (11, 5)
    reasons = {(b.document_type, b.field): b.reason for b in breaches(scores, THRESHOLDS)}
    assert reasons[("dni", "sex")] == "omission rate 1.000 > 0.02"


def test_an_extra_list_item_is_a_fabrication() -> None:
    def duplicate(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "poder":
            answer["lists"]["attorneys"] *= 2

    scores, _ = evaluate(tampered(duplicate))
    assert scores.by_field[("poder", "attorneys.dni")].fabricated == 3


def test_a_label_without_a_value_is_correct_only_when_nothing_is_grounded() -> None:
    def invent_validity(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "poder" and "valid_until" not in answer["fields"]:
            quote = "El 5 de septiembre de 2024"
            answer["fields"]["valid_until"] = {"value": "2024-09-05", "page": 1, "quote": quote}

    validity = evaluate(tampered(invent_validity))[0].by_field[("poder", "valid_until")]
    assert (validity.fabricated, validity.correct) == (1, 2)


def test_field_overrides_change_the_limit() -> None:
    scores = Scores()
    scores.by_field[("dni", "sex")] = FieldScore(total=10, labelled=10, correct=9, omitted=1)
    assert len(breaches(scores, THRESHOLDS)) == 2
    relaxed = THRESHOLDS | {"fields": {"dni.sex": {"min_accuracy": 0.9, "max_omission_rate": 0.1}}}
    assert breaches(scores, relaxed) == []


def test_the_command_prints_the_table_writes_results_and_fails_on_a_breach(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "settings", lambda: Settings(llm_mode="fake"))
    strict = tmp_path / "thresholds.json"
    strict.write_text(json.dumps({"default": {"min_accuracy": 1.0, "max_omission_rate": 0.0}, "fields": {}}))
    monkeypatch.setattr(run, "THRESHOLDS", strict)
    monkeypatch.setattr(run, "OUTPUT", tmp_path / "out")
    run.main()
    out = capsys.readouterr().out
    assert out.splitlines()[0].split() == [
        "document",
        "type",
        "field",
        "n",
        "accuracy",
        "omission",
        "fabricated",
        "rejected",
    ]
    assert "30 documents, 54 fields, LLM mode fake" in out
    report = json.loads((tmp_path / "out" / "results.json").read_text())
    assert report["breaches"] == []
    assert len(report["fields"]) == 54

    failing = Scores()
    failing.by_field[("dni", "sex")] = FieldScore(total=1, labelled=1, omitted=1)
    monkeypatch.setattr(run, "evaluate", lambda _provider: (failing, 1))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    with pytest.raises(SystemExit) as exit_info:
        run.main()
    assert exit_info.value.code == 1
    assert "BREACH dni.sex: accuracy 0.000 < 1.0" in capsys.readouterr().err


def test_the_table_has_a_row_per_field() -> None:
    scores = Scores()
    scores.by_field[("poder", "acting")] = FieldScore(total=3, labelled=3, correct=3)
    assert table(scores).splitlines()[1].split() == ["poder", "acting", "3", "1.000", "0.000", "0", "0"]


def test_a_replayed_run_scores_like_the_recorded_one(tmp_path: Path) -> None:
    recorded, _ = evaluate(RecordingProvider(FakeProvider(RESPONDERS), tmp_path))
    replayed, documents = evaluate(ReplayProvider(tmp_path, "fake"))
    assert documents == 30
    assert replayed.by_field == recorded.by_field


def dataset_with(tmp_path: Path, labels: dict[str, dict[str, Any]]) -> Path:
    (tmp_path / "labels").mkdir()
    (tmp_path / "documents").mkdir()
    for doc_id, label in labels.items():
        (tmp_path / "labels" / f"{doc_id}.json").write_text(json.dumps(label))
        (tmp_path / "documents" / f"{doc_id}.pdf").write_bytes(
            (SYNTHETIC / "documents" / f"{doc_id}.pdf").read_bytes()
        )
    manifest = {"as_of": "2026-12-01", "documents": [{"id": doc_id} for doc_id in labels]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_a_legible_document_without_a_schema_fails_instead_of_leaving_the_score(tmp_path: Path) -> None:
    dataset = dataset_with(tmp_path, {"30799900013-poder": {"document_type": "factura"}})
    with pytest.raises(UnscoredDocument, match="30799900013-poder"):
        evaluate(FakeProvider(RESPONDERS), dataset)


def test_a_dataset_with_nothing_to_score_fails(tmp_path: Path) -> None:
    dataset = dataset_with(tmp_path, {"30799900013-poder": {"document_type": "poder", "legible": False}})
    with pytest.raises(UnscoredDocument):
        evaluate(FakeProvider(RESPONDERS), dataset)


@pytest.mark.parametrize(
    ("row", "rejected"), [({}, 0), ({"shares": {"value": 5, "page": 1, "quote": "no such text"}}, 5)]
)
def test_extra_empty_or_rejected_rows_are_fabrications(row: dict[str, Any], rejected: int) -> None:
    def pad(document_type: str, answer: dict[str, Any]) -> None:
        if document_type == "registro_acciones":
            answer["lists"]["holders"].append(row)

    shares = evaluate(tampered(pad))[0].by_field[("registro_acciones", "holders.shares")]
    assert (shares.total, shares.correct, shares.fabricated, shares.rejected) == (16, 11, 5, rejected)


def test_integers_compare_exactly() -> None:
    assert not matches(1_000_000_001, 1_000_000_000)
    assert not matches(60.0, 60)
    assert matches(60.0 + 1e-10, 60.0)
    assert not matches(60.0 + 1e-8, 60.0)
    assert matches(" pampa  sur ", "PAMPA SUR")
