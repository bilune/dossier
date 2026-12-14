"""Responders that stand in for models under the fake LLM provider (ADR 0014): deterministic readers
of the prompt, written against the synthetic documents' wording."""

import re
from typing import Any

from legajo.llm.provider import Prompt

TITLES = (
    (re.compile(r"CONSTANCIA DE INSCRIPCI[OÓ]N"), "constancia_inscripcion_arca"),
    (re.compile(r"REGISTRO NACIONAL DE LAS PERSONAS"), "dni"),
    (re.compile(r"ACTA DE DESIGNACI[OÓ]N|DESIGNACI[OÓ]N DE AUTORIDADES"), "acta_designacion_autoridades"),
    (re.compile(r"REGISTRO DE (ACCIONES|CUOTAS)"), "registro_acciones"),
    (re.compile(r"ESCRITURA DE PODER|\bPODER (GENERAL|ESPECIAL)"), "poder"),
    (re.compile(r"ESTATUTO SOCIAL|CONTRATO SOCIAL|INSTRUMENTO CONSTITUTIVO"), "estatuto"),
)
# Titles sit at the top; the earliest match is the title, a later mention must not decide the type.
TITLE_CHARS = 200


def classify(prompt: Prompt) -> dict[str, Any]:
    head = str(prompt.input["excerpt"])[:TITLE_CHARS].upper()
    found = [(m.start(), document_type) for pattern, document_type in TITLES if (m := pattern.search(head))]
    if not found:
        return {"document_type": "unknown", "confidence": 0.2}
    return {"document_type": min(found)[1], "confidence": 0.97}


RESPONDERS = {"classify": classify}
