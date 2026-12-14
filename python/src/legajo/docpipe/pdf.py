"""Reading uploaded PDFs: page texts and, for pages without a text layer, the resolution of their
largest image, which is what legibility is judged on."""

import io
from dataclasses import dataclass
from typing import cast

from PIL import Image
from pypdf import PageObject, PdfReader
from pypdf.errors import PdfReadError

POINTS_PER_INCH = 72


class UnreadablePdf(ValueError):
    pass


class EncryptedPdf(ValueError):
    pass


@dataclass(frozen=True)
class Page:
    number: int  # 1-based
    text: str
    image_dpi: float | None  # of the widest image, when the page has any


@dataclass(frozen=True)
class Pdf:
    pages: tuple[Page, ...]

    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)


def read(data: bytes) -> Pdf:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise EncryptedPdf("the PDF is password-protected")
        return Pdf(tuple(_page(n, page) for n, page in enumerate(reader.pages, start=1)))
    except (PdfReadError, ValueError, KeyError, TypeError) as error:
        if isinstance(error, EncryptedPdf):
            raise
        raise UnreadablePdf(str(error)) from error


def _page(number: int, page: PageObject) -> Page:
    text = page.extract_text() or ""
    images = [cast(Image.Image | None, file.image) for file in page.images]  # pyright: ignore[reportUnknownMemberType]
    widths = [image.width for image in images if image is not None]
    page_inches = float(page.mediabox.width) / POINTS_PER_INCH
    # Scans fill the page, so the widest image's pixels over the page width is its resolution.
    dpi = max(widths) / page_inches if widths else None
    return Page(number, text, dpi)
