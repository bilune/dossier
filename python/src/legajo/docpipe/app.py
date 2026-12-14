"""Document pipeline service: instant validation and classification of uploads."""

import hashlib
from typing import Annotated, Literal

from fastapi import FastAPI, Query, Request
from starlette.concurrency import run_in_threadpool

from legajo.common.settings import Settings, settings
from legajo.contracts.document_validation import DocumentValidation
from legajo.docpipe import intake
from legajo.docpipe.fake_models import RESPONDERS
from legajo.llm.fake import FakeProvider
from legajo.llm.provider import Provider
from legajo.llm.replay import ReplayProvider

DeclaredType = Literal[
    "constancia_inscripcion_arca",
    "estatuto",
    "acta_designacion_autoridades",
    "registro_acciones",
    "poder",
    "dni",
]


def provider_from(config: Settings) -> Provider:
    if config.llm_mode == "replay":
        return ReplayProvider(config.llm_replay_dir, config.llm_replay_model)
    return FakeProvider(RESPONDERS)


def create_app(provider: Provider) -> FastAPI:
    app = FastAPI(title="legajo document pipeline")

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.post("/documents/validate")
    async def validate(  # pyright: ignore[reportUnusedFunction]
        request: Request, declared_type: Annotated[DeclaredType | None, Query()] = None
    ) -> DocumentValidation:
        """Validates and classifies the PDF sent as the request body. The body is buffered only up to the
        size limit; past it the rest is hashed and dropped. Parsing runs off the event loop."""
        digest = hashlib.sha256()
        body = bytearray()
        size = 0
        async for chunk in request.stream():
            digest.update(chunk)
            size += len(chunk)
            body.extend(chunk[: max(0, intake.MAX_BYTES + 1 - len(body))])
        if size > intake.MAX_BYTES:
            return intake.oversized(digest.hexdigest(), bytes(body), declared_type)
        return await run_in_threadpool(intake.validate, bytes(body), declared_type, provider)

    return app


def default_app() -> FastAPI:
    return create_app(provider_from(settings()))
