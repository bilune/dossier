import os
from functools import cache
from pathlib import Path

from psycopg.conninfo import make_conninfo
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _database_url_from_pg_env() -> str:
    """The same PG* variables Docker Compose and Rails read, with the stack's defaults."""
    env = os.environ.get
    return make_conninfo(
        host=env("PGHOST", "localhost"),
        port=env("PGPORT", "5433"),
        user=env("PGUSER", "legajo"),
        password=env("PGPASSWORD", "legajo"),
        dbname="legajo_development",
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEGAJO_", extra="ignore")

    database_url: str = Field(default_factory=_database_url_from_pg_env)
    sim_url: str = "http://localhost:8090"
    llm_mode: str = "fake"
    otel_endpoint: str | None = Field(
        default=None, validation_alias=AliasChoices("LEGAJO_OTEL_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT")
    )
    # The local stack's evidence store (compose.yaml); development values only.
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "legajo"
    s3_secret_key: str = "legajo-dev-only"  # noqa: S105
    s3_bucket: str = "evidence"
    arca_credentials_dir: Path = Path(".local/arca")
    arca_represented_cuit: str = "30799900013"


@cache
def settings() -> Settings:
    return Settings()
