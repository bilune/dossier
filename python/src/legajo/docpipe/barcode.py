"""Reading the PDF417 barcode printed on the front of a DNI."""

import io
from typing import cast

import zxingcpp
from PIL import Image
from pypdf import PdfReader

from legajo.common.dni import DniBarcode

PDF417 = zxingcpp.BarcodeFormats(zxingcpp.BarcodeFormat.PDF417)


def read_dni_barcode(data: bytes) -> DniBarcode | None:
    """The first DNI front payload among the document's images, or None when there is none."""
    for page in PdfReader(io.BytesIO(data)).pages:
        for file in page.images:
            image = cast(Image.Image | None, file.image)  # pyright: ignore[reportUnknownMemberType]
            if image is None:
                continue
            for result in zxingcpp.read_barcodes(image, formats=PDF417):  # pyright: ignore[reportUnknownMemberType]
                if barcode := DniBarcode.decode(result.text):
                    return barcode
    return None
