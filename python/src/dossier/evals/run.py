"""`make evals`: extracts every legible labelled synthetic document with the configured provider,
prints the per-field table, writes `evals/out/results.json` and fails on any threshold breach."""

import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from dossier.common.settings import settings
from dossier.docpipe.app import provider_from
from dossier.docpipe.extract import extract
from dossier.docpipe.intake import readable
from dossier.docpipe.schemas import SCHEMAS
from dossier.evals.score import FieldScore, Scores, score_document
from dossier.llm.provider import Provider

REPOSITORY = Path(__file__).parents[4]
DATASET = REPOSITORY / "fixtures" / "synthetic"
THRESHOLDS = REPOSITORY / "evals" / "thresholds.json"
OUTPUT = REPOSITORY / "evals" / "out"


class UnscoredDocument(Exception):
    """A legible labelled document no extraction schema covers: it would silently leave the score."""


@dataclass(frozen=True)
class Threshold:
    min_accuracy: float
    max_omission_rate: float


@dataclass(frozen=True)
class Breach:
    document_type: str
    field: str
    reason: str


def evaluate(provider: Provider, dataset: Path = DATASET) -> tuple[Scores, int]:
    """Scores over every legible labelled document, and how many were extracted. Only documents
    labelled illegible are skipped (intake rejects them before extraction)."""
    manifest = json.loads((dataset / "manifest.json").read_text())
    as_of = date.fromisoformat(manifest["as_of"])
    scores, documents = Scores(), 0
    for entry in manifest["documents"]:
        label = json.loads((dataset / "labels" / f"{entry['id']}.json").read_text())
        if label.get("legible", True) is False:
            continue
        schema = SCHEMAS.get(label["document_type"])
        if schema is None:
            raise UnscoredDocument(f"{entry['id']}: no extraction schema for {label['document_type']}")
        data = (dataset / "documents" / f"{entry['id']}.pdf").read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        extraction = extract(readable(data), data, sha256, schema.document_type, provider, as_of)
        scores.add(score_document(extraction, label, schema))
        documents += 1
    if not documents:
        raise UnscoredDocument(f"{dataset}: no document to score")
    return scores, documents


def load_thresholds(path: Path = THRESHOLDS) -> dict[str, Any]:
    return json.loads(path.read_text())


def threshold_for(thresholds: dict[str, Any], document_type: str, field: str) -> Threshold:
    override = thresholds.get("fields", {}).get(f"{document_type}.{field}", {})
    return Threshold(**(thresholds["default"] | override))


def breaches(scores: Scores, thresholds: dict[str, Any]) -> list[Breach]:
    found: list[Breach] = []
    for (document_type, field), score in sorted(scores.by_field.items()):
        limit = threshold_for(thresholds, document_type, field)
        if score.fabricated:
            found.append(Breach(document_type, field, f"{score.fabricated} fabricated (allowed 0)"))
        if score.accuracy < limit.min_accuracy:
            found.append(
                Breach(document_type, field, f"accuracy {score.accuracy:.3f} < {limit.min_accuracy}")
            )
        if score.omission_rate > limit.max_omission_rate:
            reason = f"omission rate {score.omission_rate:.3f} > {limit.max_omission_rate}"
            found.append(Breach(document_type, field, reason))
    return found


def table(scores: Scores) -> str:
    header = ("document type", "field", "n", "accuracy", "omission", "fabricated", "rejected")
    rows = [header] + [
        (
            document_type,
            field,
            str(s.total),
            f"{s.accuracy:.3f}",
            f"{s.omission_rate:.3f}",
            str(s.fabricated),
            str(s.rejected),
        )
        for (document_type, field), s in sorted(scores.by_field.items())
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]
    return "\n".join(
        "  ".join(
            cell.ljust(w) if i < 2 else cell.rjust(w)
            for i, (cell, w) in enumerate(zip(row, widths, strict=True))
        )
        for row in rows
    )


def results(scores: Scores, documents: int, found: list[Breach], mode: str) -> dict[str, Any]:
    def row(key: tuple[str, str], score: FieldScore) -> dict[str, Any]:
        return {
            "document_type": key[0],
            "field": key[1],
            "total": score.total,
            "labelled": score.labelled,
            "correct": score.correct,
            "omitted": score.omitted,
            "fabricated": score.fabricated,
            "rejected": score.rejected,
            "accuracy": score.accuracy,
            "omission_rate": score.omission_rate,
        }

    return {
        "llm_mode": mode,
        "documents": documents,
        "fields": [row(key, score) for key, score in sorted(scores.by_field.items())],
        "breaches": [b.__dict__ for b in found],
    }


def main() -> None:
    config = settings()
    scores, documents = evaluate(provider_from(config))
    found = breaches(scores, load_thresholds(THRESHOLDS))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = results(scores, documents, found, config.llm_mode)
    (OUTPUT / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(table(scores))
    print(f"\n{documents} documents, {len(scores.by_field)} fields, LLM mode {config.llm_mode}")
    for breach in found:
        print(f"BREACH {breach.document_type}.{breach.field}: {breach.reason}", file=sys.stderr)
    if found:
        sys.exit(1)
