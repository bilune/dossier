"""Document pipeline service: instant validation, classification and extraction of uploads."""

import hashlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry import metrics, trace
from opentelemetry.propagate import extract as extract_context
from opentelemetry.trace import SpanKind
from starlette.concurrency import run_in_threadpool

from legajo.common.settings import Settings, settings
from legajo.contracts.document_extraction import DocumentExtraction
from legajo.contracts.document_pages import DocumentPages, PageText
from legajo.contracts.document_validation import DocumentValidation
from legajo.docpipe import extract as extraction
from legajo.docpipe import intake
from legajo.docpipe.fake_models import RESPONDERS
from legajo.llm.fake import FakeProvider
from legajo.llm.provider import Provider
from legajo.llm.replay import ReplayProvider
from legajo.llm.traced import TracedProvider

tracer = trace.get_tracer("legajo.docpipe")
request_duration = metrics.get_meter("legajo.docpipe").create_histogram(
    "legajo.docpipe.duration", unit="s", description="Time the pipeline took to answer, per path and status"
)

DocumentType = Literal[
    "constancia_inscripcion_arca",
    "estatuto",
    "acta_designacion_autoridades",
    "registro_acciones",
    "poder",
    "dni",
]


# An upload intake rejects, or malformed query parameters (FastAPI's own shape).
REJECTED: dict[str, Any] = {
    "description": "Rejected upload or invalid parameters",
    "content": {
        "application/json": {
            "schema": {
                "oneOf": [
                    {"$ref": "#/components/schemas/DocumentValidation"},
                    {"$ref": "#/components/schemas/HTTPValidationError"},
                ]
            }
        }
    },
}


def refused(rejection: DocumentValidation) -> JSONResponse:
    return JSONResponse(rejection.model_dump(mode="json"), status_code=422)


@dataclass(frozen=True)
class Upload:
    sha256: str
    data: bytes  # the whole body, or its first MAX_BYTES + 1 bytes when oversized
    oversized: bool


async def bounded_body(request: Request) -> Upload:
    """The request body, buffered only up to the size limit; past it the rest is hashed and dropped."""
    digest = hashlib.sha256()
    body = bytearray()
    size = 0
    async for chunk in request.stream():
        digest.update(chunk)
        size += len(chunk)
        body.extend(chunk[: max(0, intake.MAX_BYTES + 1 - len(body))])
    return Upload(digest.hexdigest(), bytes(body), size > intake.MAX_BYTES)


def provider_from(config: Settings) -> Provider:
    if config.llm_mode == "replay":
        return TracedProvider(ReplayProvider(config.llm_replay_dir, config.llm_replay_model))
    return TracedProvider(FakeProvider(RESPONDERS))


def create_app(provider: Provider) -> FastAPI:
    app = FastAPI(title="legajo document pipeline")

    @app.middleware("http")
    async def traced(  # pyright: ignore[reportUnusedFunction]
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Joins the caller's trace from its traceparent header. The span names the path only: the
        query and the body carry document data."""
        path = request.url.path
        started = time.perf_counter()
        with tracer.start_as_current_span(
            f"{request.method} {path}", context=extract_context(request.headers), kind=SpanKind.SERVER
        ) as span:
            response = await call_next(request)
            span.set_attribute("http.response.status_code", response.status_code)
        request_duration.record(time.perf_counter() - started, {"path": path, "status": response.status_code})
        return response

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.post("/documents/validate")
    async def validate(  # pyright: ignore[reportUnusedFunction]
        request: Request, declared_type: Annotated[DocumentType | None, Query()] = None
    ) -> DocumentValidation:
        """Validates and classifies the PDF sent as the request body. Parsing runs off the event loop."""
        upload = await bounded_body(request)
        if upload.oversized:
            return intake.oversized(upload.sha256, upload.data, declared_type)
        return await run_in_threadpool(intake.validate, upload.data, declared_type, provider)

    @app.post(
        "/documents/extract",
        response_model=DocumentExtraction,
        responses={422: REJECTED},
    )
    async def extract(  # pyright: ignore[reportUnusedFunction]
        request: Request,
        document_type: Annotated[DocumentType, Query()],
        as_of: Annotated[date | None, Query()] = None,
    ) -> DocumentExtraction | JSONResponse:
        """Extracts the fields of a PDF of the given type; an upload intake rejects answers 422 with
        the intake's errors. Expiry findings are relative to `as_of`, today by default."""
        upload = await bounded_body(request)
        if upload.oversized:
            return refused(intake.oversized(upload.sha256, upload.data, None))
        try:
            document = await run_in_threadpool(intake.readable, upload.data)
        except intake.Rejected as rejection:
            return refused(intake.rejected(upload.sha256, None, rejection))
        reference = as_of or datetime.now(UTC).date()
        return await run_in_threadpool(
            extraction.extract, document, upload.data, upload.sha256, document_type, provider, reference
        )

    @app.post("/documents/pages", response_model=DocumentPages, responses={422: REJECTED})
    async def pages(request: Request) -> DocumentPages | JSONResponse:  # pyright: ignore[reportUnusedFunction]
        """The text of each page of the PDF, as extraction reads it: field spans are offsets into
        these strings."""
        upload = await bounded_body(request)
        if upload.oversized:
            return refused(intake.oversized(upload.sha256, upload.data, None))
        try:
            document = await run_in_threadpool(intake.readable, upload.data)
        except intake.Rejected as rejection:
            return refused(intake.rejected(upload.sha256, None, rejection))
        return DocumentPages(pages=[PageText(number=page.number, text=page.text) for page in document.pages])

    return app


def default_app() -> FastAPI:
    return create_app(provider_from(settings()))
