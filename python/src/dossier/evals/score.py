"""Scoring one extraction against its label, field by field. List items are aligned by position; a
missing item counts as omissions, an extra one as fabrications."""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from dossier.contracts.document_extraction import DocumentExtraction, ExtractedField
from dossier.docpipe.schemas import Schema
from dossier.docpipe.values import fold


@dataclass
class FieldScore:
    total: int = 0
    labelled: int = 0  # cases whose label has a value
    correct: int = 0
    omitted: int = 0  # labelled values not grounded
    fabricated: int = 0  # grounded values that differ from the label or have no label
    rejected: int = 0  # answers the verifier refused (counted in omitted when labelled)

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 1.0

    @property
    def omission_rate(self) -> float:
        return self.omitted / self.labelled if self.labelled else 0.0

    def add(self, other: FieldScore) -> None:
        for name in ("total", "labelled", "correct", "omitted", "fabricated", "rejected"):
            setattr(self, name, getattr(self, name) + getattr(other, name))


@dataclass
class Scores:
    by_field: dict[tuple[str, str], FieldScore] = field(default_factory=lambda: defaultdict(FieldScore))

    def add(self, other: Scores) -> None:
        for key, score in other.by_field.items():
            self.by_field[key].add(score)


def matches(value: Any, expected: Any) -> bool:
    """Integers compare exactly; decimals (percentages) up to float representation error."""
    if isinstance(expected, int) and not isinstance(expected, bool):
        return type(value) is int and value == expected
    if isinstance(expected, float):
        return isinstance(value, int | float) and math.isclose(value, expected, rel_tol=0, abs_tol=1e-9)
    return fold(str(value)) == fold(str(expected))


def score_field(predicted: ExtractedField | None, expected: Any) -> FieldScore:
    grounded = predicted is not None and predicted.status == "grounded"
    right = grounded and expected is not None and matches(predicted.value, expected)  # pyright: ignore[reportOptionalMemberAccess]
    return FieldScore(
        total=1,
        labelled=int(expected is not None),
        correct=int(right or (expected is None and not grounded)),
        omitted=int(expected is not None and not grounded),
        fabricated=int(grounded and not right),
        rejected=int(predicted is not None and predicted.status == "rejected"),
    )


def unmatched_item(predicted: ExtractedField | None) -> FieldScore:
    """A field of a list item the label does not have: the invented row is the error, whatever the
    verifier made of its fields."""
    rejected = predicted is not None and predicted.status == "rejected"
    return FieldScore(total=1, fabricated=1, rejected=int(rejected))


def labelled_items(label: dict[str, Any], name: str, kinds: dict[str, Any]) -> list[dict[str, Any]]:
    """A label's list as groups: a list of plain values (the poder's powers) is a one-field group."""
    [only, *_] = kinds
    items: list[Any] = label.get(name) or []
    return [item if isinstance(item, dict) else {only: item} for item in items]


def score_document(extraction: DocumentExtraction, label: dict[str, Any], schema: Schema) -> Scores:
    scores = Scores()
    for name in schema.fields:
        scores.by_field[(schema.document_type, name)] = score_field(
            extraction.fields.get(name), label.get(name)
        )
    for name, kinds in schema.lists.items():
        predicted = extraction.lists.get(name, [])
        expected = labelled_items(label, name, kinds)
        for index in range(max(len(predicted), len(expected))):
            for part in kinds:
                key = (schema.document_type, f"{name}.{part}")
                item: dict[str, ExtractedField] = predicted[index] if index < len(predicted) else {}
                if index >= len(expected):
                    scores.by_field[key].add(unmatched_item(item.get(part)))
                    continue
                scores.by_field[key].add(score_field(item.get(part), expected[index].get(part)))
    return scores
