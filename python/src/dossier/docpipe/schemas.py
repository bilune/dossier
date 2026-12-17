"""Extraction schemas: for each document type, the scalar fields and the repeated groups to read, with
the kind each value is read as (`values.Kind`). The version changes whenever a field does."""

from dataclasses import dataclass

from dossier.docpipe.values import Kind


@dataclass(frozen=True)
class Schema:
    document_type: str
    version: int
    fields: dict[str, Kind]
    lists: dict[str, dict[str, Kind]]

    @property
    def name(self) -> str:
        return f"{self.document_type}@{self.version}"

    def output_schema(self) -> dict[str, object]:
        """The JSON Schema the model answers in: per field a value, the page and a verbatim quote."""
        answer = {
            "type": ["object", "null"],
            "required": ["value", "page", "quote"],
            "properties": {
                "value": {"type": ["string", "number", "null"]},
                "page": {"type": "integer", "minimum": 1},
                "quote": {"type": "string"},
            },
        }

        def group(fields: dict[str, Kind]) -> dict[str, object]:
            return {
                "type": "object",
                "properties": {name: answer | {"x-kind": kind} for name, kind in fields.items()},
            }

        return {
            "type": "object",
            "properties": {
                "fields": group(self.fields),
                "lists": {
                    "type": "object",
                    "properties": {
                        name: {"type": "array", "items": group(f)} for name, f in self.lists.items()
                    },
                },
            },
        }


SCHEMAS = {
    s.document_type: s
    for s in (
        Schema(
            "constancia_inscripcion_arca",
            1,
            {
                "cuit": "cuit",
                "legal_name": "text",
                "legal_form": "legal_form",
                "tax_status": "text",
                "fiscal_address": "text",
                "main_activity": "text",
                "issued_on": "date",
            },
            {},
        ),
        Schema(
            "dni",
            1,
            {
                "document_number": "digits",
                "last_name": "text",
                "first_name": "text",
                "sex": "text",
                "copy": "text",
                "birth_date": "date",
                "issued_on": "date",
                "expires_on": "date",
                "procedure_number": "digits",
            },
            {},
        ),
        Schema(
            "estatuto",
            1,
            {
                "legal_name": "text",
                "legal_form": "legal_form",
                "legal_address": "text",
                "jurisdiction": "text",
                "registry": "text",
                "registration_number": "digits",
                "registered_on": "date",
                "capital_amount": "integer",
                "share_count": "integer",
                "par_value": "integer",
                "mandate_years": "integer",
                "representation": "text",
            },
            {},
        ),
        Schema(
            "acta_designacion_autoridades",
            1,
            {"legal_name": "text", "meeting_on": "date"},
            {
                "officers": {
                    "name": "text",
                    "dni": "digits",
                    "role": "text",
                    "mandate_start": "date",
                    "mandate_end": "date",
                }
            },
        ),
        Schema(
            "registro_acciones",
            1,
            {"legal_name": "text", "total_shares": "integer"},
            {
                "holders": {
                    "name": "text",
                    "id_type": "id_type",
                    "id": "digits",
                    "share_class": "text",
                    "shares": "integer",
                    "percentage": "percentage",
                }
            },
        ),
        Schema(
            "poder",
            1,
            {
                "grantor": "text",
                "grantor_cuit": "cuit",
                "granted_on": "date",
                "notary": "text",
                "notary_registry": "digits",
                "signed_by": "text",
                "acting": "text",
                "valid_until": "date",
            },
            {"attorneys": {"name": "text", "dni": "digits"}, "powers": {"power": "power"}},
        ),
    )
}
