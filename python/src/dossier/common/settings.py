import os
from functools import cache
from pathlib import Path
from typing import Literal

from psycopg.conninfo import make_conninfo
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_STACK_ROLE = "dossier"  # compose.yaml's Postgres user and password; local Docker only


def database_url_from_pg_env(dbname: str = "dossier_development") -> str:
    """The same PG* variables Docker Compose and Rails read, with the stack's defaults."""
    env = os.environ.get
    return make_conninfo(
        host=env("PGHOST", "localhost"),
        port=env("PGPORT", "5433"),
        user=env("PGUSER", LOCAL_STACK_ROLE),
        password=env("PGPASSWORD", LOCAL_STACK_ROLE),
        dbname=dbname,
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DOSSIER_", extra="ignore")

    database_url: str = Field(default_factory=database_url_from_pg_env)
    sim_url: str = "http://localhost:8090"
    llm_mode: Literal["fake", "replay"] = "fake"
    llm_replay_dir: Path = Path("fixtures/llm")
    llm_replay_model: str = "fake"
    otel_endpoint: str | None = Field(
        default=None, validation_alias=AliasChoices("DOSSIER_OTEL_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT")
    )
    # The local stack's evidence store (compose.yaml); development values only.
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "dossier"
    s3_secret_key: str = "dossier-dev-only"  # noqa: S105
    s3_bucket: str = "evidence"
    arca_credentials_dir: Path = Path(".local/arca")
    arca_represented_cuit: str = "30799900013"
    capability_catalog: Path | None = None
    vendor_api_key: str = "dossier-dev-only"


@cache
def settings() -> Settings:
    return Settings()
