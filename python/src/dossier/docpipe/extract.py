"""Extraction: one model call per document, answered field by field with a value, a page and a quote,
then grounded and validated (ADR 0006: typed step, deterministic checks, never trusted blindly)."""

from datetime import date
from typing import Any

from dossier.contracts.document_extraction import DocumentExtraction
from dossier.docpipe import pdf, validators
from dossier.docpipe.barcode import read_dni_barcode
from dossier.docpipe.schemas import SCHEMAS, Schema
from dossier.docpipe.verify import ground_group
from dossier.llm.provider import Prompt, Provider

TASK = "extract"


def prompt(document: pdf.Pdf, document_sha256: str, schema: Schema) -> Prompt:
    return Prompt(
        TASK,
        schema.name,
        {
            "document_sha256": document_sha256,
            "document_type": schema.document_type,
            "pages": [p.text for p in document.pages],
        },
        schema.output_schema(),
    )


def extract(
    document: pdf.Pdf, data: bytes, document_sha256: str, document_type: str, provider: Provider, as_of: date
) -> DocumentExtraction:
    """Reads a document that passed intake (`intake.readable`), of a type with a schema."""
    schema = SCHEMAS[document_type]
    pages = [p.text for p in document.pages]
    output = provider.complete(prompt(document, document_sha256, schema)).output
    fields = ground_group(schema.fields, output.get("fields"), pages)
    answered_lists: dict[str, Any] = output.get("lists") if isinstance(output.get("lists"), dict) else {}  # pyright: ignore[reportAssignmentType]
    lists = {
        name: [ground_group(kinds, item, pages) for item in _items(answered_lists.get(name))]
        for name, kinds in schema.lists.items()
    }
    match document_type:
        case "dni":
            findings = validators.dni_barcode(fields, read_dni_barcode(data))
        case "estatuto":
            findings = validators.estatuto_capital(fields)
        case "acta_designacion_autoridades":
            findings = validators.acta_mandates(lists["officers"], as_of)
        case "registro_acciones":
            findings = validators.shareholdings(fields, lists["holders"])
        case "poder":
            findings = validators.poder_validity(fields, as_of)
        case _:
            findings = []
    return DocumentExtraction(
        document_sha256=document_sha256,
        document_type=document_type,  # pyright: ignore[reportArgumentType]
        schema_version=schema.name,
        fields=fields,
        lists=lists,
        findings=findings,
    )


def _items(answer: Any) -> list[Any]:
    return answer if isinstance(answer, list) else []  # pyright: ignore[reportUnknownVariableType]
