from pathlib import Path
from typing import Any

import pytest

from dossier.common.settings import settings
from dossier.connectors.ar_arca.credentials import generate_development
from dossier.sim import __main__ as sim_main


def test_the_simulator_runs_without_access_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    generate_development(tmp_path)
    monkeypatch.setattr(settings(), "arca_credentials_dir", tmp_path)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(sim_main.uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    sim_main.main()
    assert calls[0]["access_log"] is False
