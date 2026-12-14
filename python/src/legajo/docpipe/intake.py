"""Instant validation of an upload (type, size, pages, legibility), then classification. Every problem
carries a code and a message that tells the uploader what to do next."""

import hashlib

from legajo.contracts.document_validation import DocumentValidation, Problem
from legajo.docpipe import pdf
from legajo.docpipe.classify import UNKNOWN, classify
from legajo.llm.provider import Provider

PDF_MAGIC = b"%PDF-"
MEGABYTE = 1024 * 1024
MAX_BYTES = 20 * MEGABYTE
MAX_PAGES = 100
# A page is legible when its text layer has at least this many characters, or when it is a scan of
# at least this resolution (scans go to the model path, ADR 0017 P-8).
MIN_TEXT_CHARS = 40
MIN_SCAN_DPI = 150


class Rejected(Exception):
    def __init__(self, *problems: Problem, page_count: int = 0) -> None:
        super().__init__(problems[0].message)
        self.problems = list(problems)
        self.page_count = page_count


def problem(code: str, message: str, page: int | None = None) -> Problem:
    return Problem.model_validate({"code": code, "message": message, "page": page})


def rejected(sha256: str, declared_type: str | None, rejection: Rejected) -> DocumentValidation:
    return DocumentValidation.model_validate(
        {
            "sha256": sha256,
            "declared_type": declared_type,
            "status": "rejected",
            "page_count": rejection.page_count,
            "document_type": None,
            "confidence": None,
            "errors": rejection.problems,
            "warnings": [],
        }
    )


def oversized(sha256: str, head: bytes, declared_type: str | None) -> DocumentValidation:
    """The answer for an upload the service stopped buffering at the size limit; `head` is what it kept."""
    problems = [] if head.startswith(PDF_MAGIC) else unsupported().problems
    return rejected(sha256, declared_type, Rejected(*problems, *too_large().problems))


def unsupported() -> Rejected:
    return Rejected(problem("unsupported_type", "Upload the document as a PDF file."))


def too_large() -> Rejected:
    return Rejected(
        problem("too_large", f"The file is over {MAX_BYTES // MEGABYTE} MB; upload a smaller PDF.")
    )


def rejection(data: bytes) -> DocumentValidation | None:
    """The rejection of an upload that cannot be processed, or None when it can."""
    try:
        readable(data)
    except Rejected as rejected_upload:
        return rejected(hashlib.sha256(data).hexdigest(), None, rejected_upload)
    return None


def validate(data: bytes, declared_type: str | None, provider: Provider) -> DocumentValidation:
    sha256 = hashlib.sha256(data).hexdigest()
    base = {"sha256": sha256, "declared_type": declared_type}
    try:
        document = readable(data)
    except Rejected as rejection:
        return rejected(sha256, declared_type, rejection)
    classification = classify(provider, document, sha256)
    warnings: list[Problem] = []
    if classification.document_type == UNKNOWN:
        warnings.append(
            problem(
                "unclassified",
                "The document type could not be recognized; check that this is the right file.",
            )
        )
    elif declared_type is not None and declared_type != classification.document_type:
        warnings.append(
            problem(
                "type_mismatch",
                f"The file was declared as {declared_type} but reads as {classification.document_type}; "
                "check that the right file was uploaded.",
            )
        )
    return DocumentValidation.model_validate(
        base
        | {
            "status": "accepted",
            "page_count": len(document.pages),
            "document_type": classification.document_type,
            "confidence": classification.confidence,
            "errors": [],
            "warnings": warnings,
        }
    )


def readable(data: bytes) -> pdf.Pdf:
    """The parsed upload, or `Rejected` with every reason it cannot be processed."""
    if not data.startswith(PDF_MAGIC):
        raise unsupported()
    if len(data) > MAX_BYTES:
        raise too_large()
    try:
        document = pdf.read(data, MAX_PAGES)
    except pdf.EncryptedPdf as error:
        raise Rejected(
            problem("encrypted", "The PDF is password-protected; upload a copy without a password.")
        ) from error
    except pdf.TooManyPages as error:
        raise Rejected(
            problem(
                "too_many_pages",
                f"The PDF has {error.count} pages; upload only this document, at most {MAX_PAGES} pages.",
            ),
            page_count=error.count,
        ) from error
    except pdf.UnreadablePdf as error:
        raise Rejected(
            problem("unreadable", "The file is damaged or not a valid PDF; export it again and re-upload it.")
        ) from error
    page_count = len(document.pages)
    if page_count == 0:
        raise Rejected(problem("empty", "The PDF has no pages; upload the complete document."))
    illegible = [p for page in document.pages if (p := legibility(page)) is not None]
    if illegible:
        raise Rejected(*illegible, page_count=page_count)
    return document


def legibility(page: pdf.Page) -> Problem | None:
    if len(page.text.strip()) >= MIN_TEXT_CHARS:
        return None
    if page.image_dpi is not None and page.image_dpi >= MIN_SCAN_DPI:
        return None
    found = f"its scan is {page.image_dpi:.0f} dpi" if page.image_dpi is not None else "it holds no image"
    return problem(
        "illegible",
        f"Page {page.number} has no readable text and {found}; upload the original PDF or a scan of at "
        f"least {MIN_SCAN_DPI} dpi.",
        page.number,
    )
