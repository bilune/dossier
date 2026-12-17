"""Reading the PDF417 barcode printed on the front of a DNI."""

import io
from typing import Any, cast

import zxingcpp
from PIL import Image
from pypdf import PageObject, PdfReader

from dossier.common.dni import DniBarcode
from dossier.docpipe.pdf import painted_images

PDF417 = zxingcpp.BarcodeFormats(zxingcpp.BarcodeFormat.PDF417)


def read_dni_barcode(data: bytes) -> DniBarcode | None:
    """The first DNI front payload among the images the document paints, each decoded once, or None
    when none reads. An image that cannot be decoded is skipped."""
    for page in PdfReader(io.BytesIO(data)).pages:
        keys = dict.fromkeys(p.key for p in painted_images(page) if p.key is not None)
        for key in keys:
            if (image := _image(page, key)) is not None:
                for result in zxingcpp.read_barcodes(image, formats=PDF417):  # pyright: ignore[reportUnknownMemberType]
                    if barcode := DniBarcode.decode(result.text):
                        return barcode
    return None


def _image(page: PageObject, key: tuple[str, ...]) -> Image.Image | None:
    lookup: Any = key[0] if len(key) == 1 else key
    try:
        return cast(Image.Image | None, page.images[lookup].image)  # pyright: ignore[reportUnknownMemberType]
    # Images that passed intake can still fail to decode (truncated or malformed data).
    except Exception:
        return None
