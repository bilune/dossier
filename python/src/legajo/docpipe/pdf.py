"""Reading uploaded PDFs: page texts and, for each page, the effective resolution of the best image it
actually draws, which is what legibility of a scan is judged on."""

import io
import logging
import math
from dataclasses import dataclass
from typing import Any, cast

from pypdf import PageObject, PdfReader
from pypdf.generic import ContentStream, DictionaryObject, StreamObject

POINTS_PER_INCH = 72
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
# A scan fills most of its page; smaller images are logos, stamps or photos.
MIN_SCAN_COVERAGE = 0.5
MAX_FORM_DEPTH = 8

# pypdf logs excerpts of malformed input, which may hold personal data, outside the redacting
# logger; an upload's problems are reported through the validation result instead.
_parser_log = logging.getLogger("pypdf")
_parser_log.addHandler(logging.NullHandler())
_parser_log.propagate = False


class UnreadablePdf(ValueError):
    pass


class EncryptedPdf(ValueError):
    pass


class TooManyPages(ValueError):
    def __init__(self, count: int) -> None:
        super().__init__(f"{count} pages")
        self.count = count


@dataclass(frozen=True)
class Page:
    number: int  # 1-based
    text: str
    image_dpi: float | None  # resolution of the page's scan; None when no image covers the page


@dataclass(frozen=True)
class Pdf:
    pages: tuple[Page, ...]

    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)


def read(data: bytes, max_pages: int) -> Pdf:
    """Parses an upload. Raises `TooManyPages` before reading any page beyond the count."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise EncryptedPdf("the PDF is password-protected")
        count = len(reader.pages)
        if count > max_pages:
            raise TooManyPages(count)
        return Pdf(tuple(_page(n, page) for n, page in enumerate(reader.pages, start=1)))
    except EncryptedPdf, TooManyPages:
        raise
    # A parser fed untrusted bytes can fail in any way; every failure is an unreadable upload.
    except Exception as error:
        raise UnreadablePdf(type(error).__name__) from error


def _page(number: int, page: PageObject) -> Page:
    return Page(number, page.extract_text() or "", _drawn_image_dpi(page))


def _drawn_image_dpi(page: PageObject) -> float | None:
    """The resolution of the page's scan: among the images its content paints (directly, through form
    XObjects or inline) that hold data and cover at least half the page, the best one's pixels over
    rendered inches, on the worse of its two axes. A logo or stamp never vouches for a page."""
    box = page.mediabox
    unit = float(page.user_unit)
    page_area = float(box.width) * float(box.height) * unit * unit
    contents = page.get_contents()
    if contents is None or page_area <= 0:
        return None
    dpis: list[float] = []

    def paint(matrix: tuple[float, ...], width: int, height: int) -> None:
        a, b, c, d = matrix[:4]
        width_in = math.hypot(a, b) * unit / POINTS_PER_INCH
        height_in = math.hypot(c, d) * unit / POINTS_PER_INCH
        covered = abs(a * d - b * c) * unit * unit
        if width_in > 0 and height_in > 0 and covered >= MIN_SCAN_COVERAGE * page_area:
            dpis.append(min(width / width_in, height / height_in))

    def walk(stream: Any, resources: DictionaryObject, start: tuple[float, ...], depth: int) -> None:
        xobjects = cast(DictionaryObject, resources.get("/XObject") or DictionaryObject())
        matrix, stack = start, list[tuple[float, ...]]()
        operations: list[tuple[Any, bytes]] = ContentStream(stream, page.pdf).operations
        for operands, operator in operations:
            if operator == b"q":
                stack.append(matrix)
            elif operator == b"Q" and stack:
                matrix = stack.pop()
            elif operator == b"cm":
                matrix = _multiply(tuple(float(v) for v in operands), matrix)
            elif operator == b"INLINE IMAGE":
                settings = cast(DictionaryObject, operands["settings"])
                if operands["data"]:
                    width = settings.get("/W", settings.get("/Width"))
                    height = settings.get("/H", settings.get("/Height"))
                    paint(matrix, int(cast(int, width)), int(cast(int, height)))
            elif operator == b"Do":
                xobject = cast(StreamObject | None, xobjects.get(operands[0]))
                if xobject is None:
                    continue
                xobject = cast(StreamObject, xobject.get_object())
                if xobject.get("/Subtype") == "/Image" and xobject.get_data():
                    paint(matrix, int(cast(int, xobject["/Width"])), int(cast(int, xobject["/Height"])))
                elif xobject.get("/Subtype") == "/Form" and depth < MAX_FORM_DEPTH:
                    form = tuple(float(v) for v in cast(list[Any], xobject.get("/Matrix") or IDENTITY))
                    inner = cast(DictionaryObject, xobject.get("/Resources") or resources)
                    walk(xobject, inner, _multiply(form, matrix), depth + 1)

    walk(contents, cast(DictionaryObject, page.get("/Resources") or DictionaryObject()), IDENTITY, 0)
    return max(dpis, default=None)


def _multiply(m: tuple[float, ...], n: tuple[float, ...]) -> tuple[float, ...]:
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return (a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u)
