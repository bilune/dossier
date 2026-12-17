"""Writes the synthetic dataset: documents/<id>.pdf, labels/<id>.json and manifest.json, which
records the SHA-256 of every file and the scenarios, so a regenerated dataset can be compared whole."""

import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from dossier.synth.documents import documents
from dossier.synth.world import AS_OF, FILES

SCENARIOS = Path(__file__).with_name("scenarios.yaml")
DEFAULT_OUTPUT = Path(__file__).parents[4] / "fixtures" / "synthetic"
GENERATED = ("documents", "labels", "manifest.json")
SYNTHETIC_DNI = re.compile(r"900000[0-9]{2}")


class InvalidScenario(ValueError):
    pass


class UnsafeOutput(ValueError):
    pass


class Injection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: str
    failure: Literal["unavailable", "rate_limited", "soap_fault", "malformed"]
    count: Annotated[int, Field(ge=1)] | None = None
    seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$")]
    description: str
    company: str
    applicant_dni: str
    documents: list[str]
    inject: list[Injection]
    findings: list[Literal["poder_expired", "mandate_expired", "shareholding_gap", "document_unreadable"]]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def load_scenarios(known_documents: set[str]) -> list[Scenario]:
    try:
        scenarios = [Scenario.model_validate(s) for s in yaml.safe_load(SCENARIOS.read_text())["scenarios"]]
    except (ValueError, KeyError, TypeError) as error:
        raise InvalidScenario(f"{SCENARIOS.name}: {error}") from error
    companies = {f.cuit for f in FILES}
    for scenario in scenarios:
        if scenario.company not in companies:
            raise InvalidScenario(f"scenario {scenario.name} names unknown company {scenario.company}")
        if not SYNTHETIC_DNI.fullmatch(scenario.applicant_dni):
            raise InvalidScenario(
                f"scenario {scenario.name} has a non-synthetic DNI {scenario.applicant_dni}"
            )
        for doc_id in scenario.documents:
            if doc_id not in known_documents:
                raise InvalidScenario(f"scenario {scenario.name} cites unknown document {doc_id}")
    return scenarios


def build_manifest(output: Path) -> dict[str, Any]:
    """Writes every document and label under `output` and returns the manifest, without writing it."""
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
    scenarios = load_scenarios({e["id"] for e in entries})
    return {
        "as_of": AS_OF.isoformat(),
        "documents": entries,
        "scenarios": [s.model_dump(exclude_none=True) for s in scenarios],
    }


def is_dataset(output: Path) -> bool:
    """Whether `output` holds only a previous synthetic dataset: the generator's entries and a manifest
    in its shape."""
    if {p.name for p in output.iterdir()} - set(GENERATED):
        return False
    try:
        manifest = json.loads((output / "manifest.json").read_text())
    except OSError, ValueError:
        return False
    return isinstance(manifest, dict) and set(manifest) == {"as_of", "documents", "scenarios"}  # pyright: ignore[reportUnknownArgumentType]


def generate(output: Path) -> dict[str, Any]:
    """Builds the dataset in a staging directory next to `output` and, only once it is complete,
    replaces `output` with it. `output` must be missing, empty or a previous dataset."""
    if output.is_symlink():
        raise UnsafeOutput(f"{output} is a symbolic link; refusing to write there")
    if output.exists() and any(output.iterdir()) and not is_dataset(output):
        raise UnsafeOutput(f"{output} holds files that are not a synthetic dataset; refusing to write there")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}-", dir=output.parent))
    try:
        (staging / "documents").mkdir()
        (staging / "labels").mkdir()
        manifest = build_manifest(staging)
        (staging / "manifest.json").write_bytes(canonical_json(manifest))
        if output.exists():
            shutil.rmtree(output)
        staging.rename(output)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return manifest


def main() -> None:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    manifest = generate(output)
    print(
        f"wrote {len(manifest['documents'])} documents and {len(manifest['scenarios'])} scenarios to {output}"
    )


if __name__ == "__main__":
    main()
