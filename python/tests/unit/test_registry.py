import dataclasses

import pytest

from dossier.connector_sdk.registry import Registry, RegistryError
from dossier.connectors.system_echo import SystemEcho


def test_finds_wildcard_country_connectors() -> None:
    assert [c.manifest.name for c in Registry([SystemEcho()]).for_capability("system.echo", "ar")] == [
        "system_echo"
    ]


def test_rejects_duplicates_and_untyped_scopes() -> None:
    with pytest.raises(RegistryError, match="already registered"):
        Registry([SystemEcho(), SystemEcho()])
    echo = SystemEcho()
    echo.manifest = dataclasses.replace(echo.manifest, result_scope="shared")  # type: ignore[arg-type]
    with pytest.raises(RegistryError, match="result_scope"):
        Registry([echo])
