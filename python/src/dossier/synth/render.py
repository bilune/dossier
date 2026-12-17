"""PDF rendering for synthetic documents: text layers in the core Helvetica font, fixed metadata, so a
document renders to the same bytes on every run."""

from datetime import UTC, date, datetime

import zxingcpp
from fpdf import FPDF
from PIL import Image, ImageDraw

CREATED_AT = datetime(2026, 12, 1, tzinfo=UTC)
MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
SHORT_MONTHS = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")


def long_date(day: date) -> str:
    return f"{day.day} de {MONTHS[day.month - 1]} de {day.year}"


def slash_date(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def card_date(day: date) -> str:
    return f"{day.day:02d} {SHORT_MONTHS[day.month - 1]} {day.year}"


def amount(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def formatted_cuit(cuit: str) -> str:
    return f"{cuit[:2]}-{cuit[2:10]}-{cuit[10]}"


def formatted_dni(dni: str) -> str:
    return amount(int(dni))


class Sheet:
    """One document: a title and paragraphs flowing over A4 pages."""

    def __init__(self, title: str) -> None:
        self._pdf = FPDF(format="A4")
        self._pdf.set_creation_date(CREATED_AT)
        self._pdf.set_title(title)
        self._pdf.set_margins(20, 20)
        self._pdf.add_page()
        self._pdf.set_font("Helvetica", "B", 13)
        self._pdf.multi_cell(0, 8, title, align="C")
        self._pdf.ln(4)
        self._pdf.set_font("Helvetica", size=11)

    def paragraph(self, text: str) -> None:
        self._pdf.multi_cell(0, 6, text)
        self._pdf.ln(3)

    def lines(self, *texts: str) -> None:
        for text in texts:
            self._pdf.cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self._pdf.ln(3)

    def page_break(self) -> None:
        self._pdf.add_page()

    def barcode(self, payload: str) -> None:
        symbol = zxingcpp.create_barcode(payload, zxingcpp.BarcodeFormat.PDF417)  # pyright: ignore[reportUnknownMemberType]
        image = Image.fromarray(symbol.to_image(scale=2))
        self._pdf.image(image, w=150)
        self._pdf.ln(3)

    def output(self) -> bytes:
        return bytes(self._pdf.output())


def scan(width: int, height: int, rows: int) -> bytes:
    """A page with no text layer: a grey image of text-like bars, at a resolution too low to read."""
    image = Image.new("L", (width, height), 235)
    draw = ImageDraw.Draw(image)
    for row in range(rows):
        top = 12 + row * (height - 24) // rows
        draw.rectangle((10, top, width - 10 - (row * 7) % 40, top + 2), fill=90)
    pdf = FPDF(format="A4")
    pdf.set_creation_date(CREATED_AT)
    pdf.add_page()
    pdf.image(image, x=0, y=0, w=210, h=297)
    return bytes(pdf.output())
