from functools import cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEGAJO_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://legajo:legajo@localhost:5433/legajo_development"
    sim_url: str = "http://localhost:8090"
    llm_mode: str = "fake"
    otel_endpoint: str | None = None
    arca_credentials_dir: Path = Path(".local/arca")
    arca_represented_cuit: str = "30799900013"


@cache
def settings() -> Settings:
    return Settings()
