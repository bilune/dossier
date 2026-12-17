"""FastAPI app simulating the external sources, with failure injection under /_control."""

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI
from pydantic import BaseModel, Field

from dossier.sim import arca, bcra, datos, sanctions, vendor
from dossier.sim.control import Control, Failure
from dossier.sim.wsaa import utcnow


class InjectRequest(BaseModel):
    """Without count or seconds the failure lasts until the service is cleared."""

    service: str
    failure: Failure
    count: int | None = Field(default=None, ge=1)
    seconds: float | None = Field(default=None, gt=0)


class ClearRequest(BaseModel):
    service: str


def create_app(trusted_certificates: set[bytes], clock: Callable[[], datetime] = utcnow) -> FastAPI:
    app = FastAPI(title="dossier source simulator")
    control = Control()

    @app.post("/_control/inject", status_code=204)
    def inject(body: InjectRequest) -> None:
        control.inject(body.service, body.failure, body.count, body.seconds)

    @app.post("/_control/clear", status_code=204)
    def clear(body: ClearRequest) -> None:
        control.clear(body.service)

    @app.post("/_control/reset", status_code=204)
    def reset() -> None:
        control.reset()

    app.include_router(arca.router(control, trusted_certificates, clock))
    app.include_router(datos.router(control))
    app.include_router(bcra.router(control))
    app.include_router(sanctions.router(control))
    app.include_router(vendor.router(control))
    return app
