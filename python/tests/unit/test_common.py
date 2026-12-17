import json

import pytest
import structlog

from dossier.common import logging
from dossier.common.cuit import is_valid
from dossier.common.redaction import redact


@pytest.mark.parametrize(
    ("cuit", "valid"),
    [("30-79990001-3", True), ("30799900021", True), ("30799900014", False), ("3079", False)],
)
def test_cuit_check_digit(cuit: str, valid: bool) -> None:
    assert is_valid(cuit) is valid


def test_redaction_masks_identifiers_only() -> None:
    assert (
        redact("cuit 30-71234567-1, dni 28.123.456, retry 3 of 250") == "cuit ****, dni ****, retry 3 of 250"
    )


def test_logs_are_json_without_identifiers(capsys: pytest.CaptureFixture[str]) -> None:
    logging.configure()
    structlog.get_logger().info(
        "lookup", cuit="20281234561", identifiers=[("ar.cuit", "30799900013")], dni=28123456, attempt=2
    )
    line = json.loads(capsys.readouterr().out)
    assert line["cuit"] == "****"
    assert line["identifiers"] == [["ar.cuit", "****"]]
    assert line["dni"] == "****"
    assert line["attempt"] == 2
    assert line["event"] == "lookup"
