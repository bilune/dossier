"""Document classification: one small-model call over the first page's text, answered with a
document type from the Argentine vocabulary and a confidence."""

from dataclasses import dataclass

from dossier.docpipe.pdf import Pdf
from dossier.llm.provider import Prompt, Provider

TASK = "classify"
PROMPT_VERSION = "classify@1"
DOCUMENT_TYPES = (
    "constancia_inscripcion_arca",
    "estatuto",
    "acta_designacion_autoridades",
    "registro_acciones",
    "poder",
    "dni",
)
UNKNOWN = "unknown"
MIN_CONFIDENCE = 0.5
# The model sees the start of the document; titles and opening clauses are enough to type it.
EXCERPT_CHARS = 2000
OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["document_type", "confidence"],
    "properties": {
        "document_type": {"enum": [*DOCUMENT_TYPES, UNKNOWN]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
}


@dataclass(frozen=True)
class Classification:
    document_type: str
    confidence: float


def prompt(pdf: Pdf, document_sha256: str) -> Prompt:
    """The digest keys the request to this exact document (ADR 0006), even when two uploads share
    their first characters."""
    return Prompt(
        TASK,
        PROMPT_VERSION,
        {
            "document_sha256": document_sha256,
            "excerpt": pdf.text()[:EXCERPT_CHARS],
            "page_count": len(pdf.pages),
        },
        OUTPUT_SCHEMA,
    )


def classify(provider: Provider, pdf: Pdf, document_sha256: str) -> Classification:
    """The document's type; `unknown` with the answer's confidence when the type is outside the
    vocabulary or under the floor, and `unknown` with confidence 0 when the confidence is malformed."""
    output = provider.complete(prompt(pdf, document_sha256)).output
    document_type = output.get("document_type")
    confidence = output.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, int | float) or not 0 <= confidence <= 1:
        return Classification(UNKNOWN, 0.0)
    if document_type not in DOCUMENT_TYPES or confidence < MIN_CONFIDENCE:
        return Classification(UNKNOWN, float(confidence))
    return Classification(document_type, float(confidence))
