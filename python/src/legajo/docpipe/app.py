"""Document pipeline service: instant validation and classification of uploads."""

from typing import Annotated, Literal

from fastapi import FastAPI, Query, Request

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
        """Validates and classifies the PDF sent as the request body."""
        return intake.validate(await request.body(), declared_type, provider)

    return app


def default_app() -> FastAPI:
    return create_app(provider_from(settings()))
