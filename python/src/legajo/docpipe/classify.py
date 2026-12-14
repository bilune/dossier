"""Document classification: one small-model call over the first page's text, answered with a
document type from the Argentine vocabulary and a confidence."""

from dataclasses import dataclass

from legajo.docpipe.pdf import Pdf
from legajo.llm.provider import Prompt, Provider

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


def prompt(pdf: Pdf) -> Prompt:
    excerpt = pdf.text()[:EXCERPT_CHARS]
    return Prompt(TASK, PROMPT_VERSION, {"excerpt": excerpt, "page_count": len(pdf.pages)}, OUTPUT_SCHEMA)


def classify(provider: Provider, pdf: Pdf) -> Classification:
    """The document's type, or `unknown` when the answer is outside the vocabulary or unsure."""
    output = provider.complete(prompt(pdf)).output
    document_type = output.get("document_type")
    confidence = output.get("confidence")
    if (
        document_type not in DOCUMENT_TYPES
        or not isinstance(confidence, int | float)
        or not 0 <= confidence <= 1
        or confidence < MIN_CONFIDENCE
    ):
        return Classification(UNKNOWN, float(confidence) if isinstance(confidence, int | float) else 0.0)
    return Classification(document_type, float(confidence))
