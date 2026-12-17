"""Responders that stand in for models under the fake LLM provider (ADR 0014): deterministic readers
of the prompt, written against the synthetic documents' wording."""

import re
from typing import Any

from dossier.docpipe import values
from dossier.docpipe.schemas import SCHEMAS
from dossier.llm.provider import Prompt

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


def words(pattern: str) -> re.Pattern[str]:
    """A pattern whose spaces match any whitespace, since text layers wrap lines anywhere."""
    return re.compile(pattern.replace(" ", r"\s+"), re.MULTILINE)


FIELD_PATTERNS: dict[str, dict[str, tuple[re.Pattern[str], ...]]] = {
    "constancia_inscripcion_arca": {
        "cuit": (words(r"CUIT:? (?P<v>\d{2}-\d{8}-\d)"),),
        "legal_name": (words(r"Denominación: (?P<v>[^\n]+)$"), words(r"certifica que (?P<v>[\s\S]+?), CUIT")),
        "legal_form": (words(r"Forma jurídica: (?P<v>[^\n]+)$"), words(r"forma jurídica (?P<v>[A-Z ]+?),")),
        "tax_status": (words(r"Estado de la clave: (?P<v>[A-Z]+)"), words(r"estado de clave (?P<v>[A-Z]+)")),
        "fiscal_address": (words(r"Domicilio fiscal: (?P<v>[^\n]+?)\.?$"),),
        "main_activity": (
            words(r"Actividad principal: (?P<v>[\s\S]+?)\n(?:Fecha de emisión|Constancia emitida)"),
        ),
        "issued_on": (
            words(r"Fecha de emisión: (?P<v>[\d/]+)"),
            words(r"emitida el (?P<v>\d+ de \w+ de \d{4})"),
        ),
    },
    "dni": {
        "last_name": (words(r"Apellido / Surname: (?P<v>[^\n]+)$"),),
        "first_name": (words(r"Nombre / Name: (?P<v>[^\n]+)$"),),
        "sex": (words(r"Sexo / Sex: (?P<v>[MFX])"),),
        "copy": (words(r"Ejemplar: (?P<v>[A-Z])"),),
        "birth_date": (words(r"Date of birth: (?P<v>\d{2} [A-Z]{3} \d{4})"),),
        "issued_on": (words(r"Date of issue: (?P<v>\d{2} [A-Z]{3} \d{4})"),),
        "expires_on": (words(r"Date of expiry: (?P<v>\d{2} [A-Z]{3} \d{4})"),),
        "document_number": (words(r"Documento / Document: (?P<v>[\d.]+)"),),
        "procedure_number": (words(r"Trámite N° (?P<v>\d+)"),),
    },
    "estatuto": {
        "legal_name": (
            words(r"se denomina (?P<v>[\s\S]+?) y tiene"),
            words(r"denominación (?P<v>[\s\S]+?) queda"),
        ),
        "legal_form": (
            words(r"una (?P<v>sociedad [\s\S]+?), con sede"),
            words(r"se denomina (?P<v>[\s\S]+?) y tiene"),
        ),
        "legal_address": (words(r"(?:domicilio legal|sede social) en (?P<v>[\s\S]+?)\.$"),),
        "jurisdiction": (words(r"Jurisdicción: (?P<v>[^\n]+?)\.$"),),
        "registry": (words(r"inscripta en (?P<v>[\s\S]+?) bajo el número"),),
        "registration_number": (words(r"bajo el número (?P<v>\d+)"),),
        "registered_on": (words(r"bajo el número \d+ el (?P<v>\d+ de \w+ de \d{4})"),),
        "capital_amount": (words(r"capital social es de \$ (?P<v>\d[\d.,]*\d|\d)"),),
        "share_count": (words(r"representado por (?P<v>\d[\d.,]*\d|\d) (?:cuotas|acciones)"),),
        "par_value": (words(r"valor nominal \$ (?P<v>\d[\d.,]*\d|\d)"),),
        "mandate_years": (words(r"dura (?P<v>\d+) ejercicios"),),
        "representation": (words(r"corresponde a (?P<v>[\s\S]+?)\.$"),),
    },
    "acta_designacion_autoridades": {
        "legal_name": (words(r"(?:socios|accionistas) de (?P<v>[\s\S]+?) (?:y resuelven|designan)"),),
        "meeting_on": (
            words(r"A los (?P<v>\d+ días del mes de \w+ de \d{4})"),
            words(r"Fecha de la reunión: (?P<v>[\d/]+)"),
        ),
    },
    "registro_acciones": {
        "legal_name": (words(r"^REGISTRO DE (?:ACCIONES|CUOTAS SOCIALES) - (?P<v>[^\n]+)$"),),
        "total_shares": (words(r"Total de (?:acciones|cuotas) emitidas: (?P<v>\d[\d.]*)\."),),
    },
    "poder": {
        "grantor": (
            words(r"en nombre y representación de (?P<v>[\s\S]+?), CUIT"),
            words(r"Otorgante: (?P<v>[\s\S]+?), CUIT"),
        ),
        "grantor_cuit": (words(r"(?:representación de|Otorgante:) [^,]+, CUIT (?P<v>\d{2}-\d{8}-\d)"),),
        "granted_on": (words(r"^El (?P<v>\d+ de \w+ de \d{4}), ante mí"), words(r"Fecha: (?P<v>[\d/]+)")),
        "notary": (words(r"ante mí, (?P<v>[^,]+), escribano"), words(r"Escribano: (?P<v>[^\n]+)$")),
        "notary_registry": (words(r"[Rr]egistro notarial:? (?P<v>\d+)"),),
        "signed_by": (
            words(r"comparece (?P<v>[\s\S]+?), DNI"),
            words(r"representada por (?P<v>[\s\S]+?), DNI"),
        ),
        "acting": (words(r"actúe en forma (?P<v>\w+)"), words(r"Actuación: (?P<v>\w+)")),
        "valid_until": (words(r"vigencia hasta el (?P<v>[\d/]+)"),),
    },
}
LIST_PATTERNS: dict[str, dict[str, tuple[re.Pattern[str], ...]]] = {
    "acta_designacion_autoridades": {
        "officers": (
            words(
                r"^(?P<role>[A-Z][A-Z ]+): (?P<name>[A-ZÁÉÍÓÚÑ ]+?), DNI (?P<dni>[\d.]+), mandato del "
                r"(?P<mandate_start>[\d/]+) al (?P<mandate_end>[\d/]+)"
            ),
            words(
                r"Cargo: (?P<role>[^\n]+)\nNombre: (?P<name>[^\n]+)\nDocumento: DNI (?P<dni>[\d.]+)\n"
                r"Inicio del mandato: (?P<mandate_start>[\d/]+)\n"
                r"Vencimiento del mandato: (?P<mandate_end>[\d/]+)"
            ),
        )
    },
    "registro_acciones": {
        "holders": (
            words(
                r"^(?P<name>[^\n]+?) - (?P<id_type>DNI|CUIT) (?P<id>[\d.-]+) - (?P<share_class>[^\n]+?) - "
                r"(?P<shares>[\d.]+) (?:acciones|cuotas) - (?P<percentage>[\d.,]+) %"
            ),
            words(
                r"Titular: (?P<name>[^\n]+)\nDocumento: (?P<id_type>DNI|CUIT) (?P<id>[\d.-]+)\n"
                r"Clase: (?P<share_class>[^\n]+)\nCantidad: (?P<shares>[\d.]+)\n"
                r"Participación: (?P<percentage>[\d.,]+) %"
            ),
        )
    },
    "poder": {
        "attorneys": (words(r"(?P<name>[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]+?), DNI (?P<dni>[\d.]+)"),),
        "powers": (words("(?P<power>" + "|".join(values.POWERS.values()) + ")"),),
    },
}
# Lists read only inside a part of the page: the attorneys among the deed's people, the powers in
# their clause.
LIST_SECTIONS: dict[str, dict[str, re.Pattern[str]]] = {
    "poder": {
        "attorneys": words(r"(?:a favor de|Apoderados:) (?P<s>[\s\S]+?)(?:, para que|\. Actuación)"),
        "powers": words(r"Facultades: (?P<s>[^.]+)\."),
    },
}


def canonical(kind: str, raw: str) -> str | int | float | None:
    """The value a careful model would answer for the text it read."""
    text = " ".join(raw.split())
    match kind:
        case "date":
            found = values.dates(text)
            return found[0].isoformat() if found else None
        case "integer":
            found = values.integers(text)
            return found[0] if found else None
        case "percentage":
            amounts = values.numbers(text)
            return float(amounts[0]) if amounts else None
        case "cuit" | "digits":
            return values.digits(text) or None
        case "id_type":
            return text.lower()
        case "legal_form":
            return values.legal_form(text)
        case "power":
            return values.power(text)
        case _:
            return text


def answer(kind: str, match: re.Match[str], group: str, page: int) -> dict[str, Any]:
    return {"value": canonical(kind, match.group(group)), "page": page, "quote": match.group(0)}


def extract(prompt: Prompt) -> dict[str, Any]:
    document_type = str(prompt.input["document_type"])
    pages = [str(p) for p in prompt.input["pages"]]
    schema = SCHEMAS[document_type]
    fields: dict[str, Any] = {}
    for name, kind in schema.fields.items():
        for pattern in FIELD_PATTERNS[document_type][name]:
            found = next(((n, m) for n, text in enumerate(pages, 1) if (m := pattern.search(text))), None)
            if found:
                fields[name] = answer(kind, found[1], "v", found[0])
                break
    lists: dict[str, list[dict[str, Any]]] = {}
    for name, kinds in schema.lists.items():
        section = LIST_SECTIONS.get(document_type, {}).get(name)
        lists[name] = [
            {field: answer(kind, match, field, number) for field, kind in kinds.items()}
            for pattern in LIST_PATTERNS[document_type][name]
            for number, page in enumerate(pages, 1)
            for text in _sections(page, section)
            for match in pattern.finditer(text)
            if not _excluded_power(kinds, match, text)
        ]
    return {"fields": fields, "lists": lists}


def _excluded_power(kinds: dict[str, values.Kind], match: re.Match[str], text: str) -> bool:
    if "power" not in kinds.values():
        return False
    code = values.power(match.group(0))
    return code is None or values.excluded(text, match.start(), match.end(), code)


def _sections(page: str, section: re.Pattern[str] | None) -> list[str]:
    return [page] if section is None else [m.group("s") for m in section.finditer(page)]


RESPONDERS = {"classify": classify, "extract": extract}
