import psycopg.conninfo
import pytest

from dossier.common.settings import Settings


def test_database_url_keeps_reserved_characters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PGPASSWORD", "x@y")
    monkeypatch.setenv("PGPORT", "6543")
    params = psycopg.conninfo.conninfo_to_dict(Settings().database_url)
    assert (params["password"], params["port"], params["host"]) == ("x@y", "6543", "localhost")
