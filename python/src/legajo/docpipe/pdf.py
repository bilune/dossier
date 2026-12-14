"""Reading uploaded PDFs: page texts and, for each page, the effective resolution of the best image it
actually draws, which is what legibility of a scan is judged on."""

import io
import logging
import math
from dataclasses import dataclass
from typing import Any, cast

from pypdf import PageObject, PdfReader
from pypdf.generic import ContentStream, DictionaryObject

POINTS_PER_INCH = 72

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
    image_dpi: float | None  # lower axis resolution of the best drawn image; None without images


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
    """Follows the page's content stream, tracking the transformation matrix, and measures every image
    XObject it paints: pixels over rendered inches, on the worse of the two axes."""
    resources = cast(DictionaryObject, page.get("/Resources") or DictionaryObject())
    xobjects = cast(DictionaryObject, resources.get("/XObject") or DictionaryObject())
    contents = page.get_contents()
    if contents is None or not xobjects:
        return None
    matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack: list[tuple[float, ...]] = []
    best: float | None = None
    operations = cast(list[tuple[list[Any], bytes]], ContentStream(contents, page.pdf).operations)
    for operands, operator in operations:
        if operator == b"q":
            stack.append(matrix)
        elif operator == b"Q" and stack:
            matrix = stack.pop()
        elif operator == b"cm":
            matrix = _multiply(tuple(float(v) for v in operands), matrix)
        elif operator == b"Do":
            image = cast(DictionaryObject | None, xobjects.get(operands[0]))
            if image is None or image.get("/Subtype") != "/Image":
                continue
            a, b, c, d = matrix[:4]
            width_in, height_in = math.hypot(a, b) / POINTS_PER_INCH, math.hypot(c, d) / POINTS_PER_INCH
            if width_in == 0 or height_in == 0:
                continue
            pixels = cast(int, image["/Width"]), cast(int, image["/Height"])
            dpi = min(int(pixels[0]) / width_in, int(pixels[1]) / height_in)
            best = dpi if best is None else max(best, dpi)
    return best


def _multiply(m: tuple[float, ...], n: tuple[float, ...]) -> tuple[float, ...]:
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return (a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u)
