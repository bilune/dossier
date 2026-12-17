"""The PDF417 payload on the front of the Argentine DNI: fields separated by '@', dates as DD/MM/YYYY."""

from dataclasses import dataclass
from datetime import date, datetime

SEPARATOR = "@"
DATE_FORMAT = "%d/%m/%Y"


@dataclass(frozen=True)
class DniBarcode:
    procedure_number: str
    last_name: str
    first_name: str
    sex: str
    document_number: str
    copy: str
    birth_date: date
    issued_on: date

    def encode(self) -> str:
        return SEPARATOR.join(
            (
                self.procedure_number,
                self.last_name,
                self.first_name,
                self.sex,
                self.document_number,
                self.copy,
                self.birth_date.strftime(DATE_FORMAT),
                self.issued_on.strftime(DATE_FORMAT),
            )
        )

    @classmethod
    def decode(cls, payload: str) -> DniBarcode | None:
        """The fields of a front barcode payload, or None when it is not one."""
        fields = payload.split(SEPARATOR)
        if len(fields) != 8:
            return None
        procedure, last, first, sex, number, copy, born, issued = fields
        try:
            return cls(
                procedure,
                last,
                first,
                sex,
                number,
                copy,
                datetime.strptime(born, DATE_FORMAT).date(),
                datetime.strptime(issued, DATE_FORMAT).date(),
            )
        except ValueError:
            return None
