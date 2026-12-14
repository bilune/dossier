"""Writes the synthetic dataset: documents/<id>.pdf, labels/<id>.json and manifest.json, which
records the SHA-256 of every file and the scenarios, so a regenerated dataset can be compared whole."""

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

from legajo.synth.documents import documents

SCENARIOS = Path(__file__).with_name("scenarios.yaml")
DEFAULT_OUTPUT = Path(__file__).parents[4] / "fixtures" / "synthetic"


class UnknownDocument(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def build_manifest(output: Path) -> dict[str, Any]:
    """Writes every document and label under `output` and returns the manifest, without writing it."""
    scenarios = yaml.safe_load(SCENARIOS.read_text())
    entries: list[dict[str, Any]] = []
    for document in documents():
        label = canonical_json(document.label)
        (output / "documents" / f"{document.doc_id}.pdf").write_bytes(document.pdf)
        (output / "labels" / f"{document.doc_id}.json").write_bytes(label)
        entries.append(
            {
                "id": document.doc_id,
                "document_type": document.label["document_type"],
                "pdf_sha256": sha256(document.pdf),
                "label_sha256": sha256(label),
            }
        )
    known = {e["id"] for e in entries}
    for scenario in scenarios["scenarios"]:
        for doc_id in scenario["documents"]:
            if doc_id not in known:
                raise UnknownDocument(f"scenario {scenario['name']} cites unknown document {doc_id}")
    return {"as_of": scenarios["as_of"], "documents": entries, "scenarios": scenarios["scenarios"]}


def generate(output: Path) -> dict[str, Any]:
    if output.exists():
        shutil.rmtree(output)
    (output / "documents").mkdir(parents=True)
    (output / "labels").mkdir()
    manifest = build_manifest(output)
    (output / "manifest.json").write_bytes(canonical_json(manifest))
    return manifest


def main() -> None:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    manifest = generate(output)
    print(
        f"wrote {len(manifest['documents'])} documents and {len(manifest['scenarios'])} scenarios to {output}"
    )


if __name__ == "__main__":
    main()
