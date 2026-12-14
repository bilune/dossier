"""The capability catalog (`contracts/capabilities.json`): what each capability answers and how
connectors are routed for it."""

from functools import cache
from pathlib import Path

from legajo.contracts.capability_catalog import Capability, CapabilityCatalog

CATALOG = Path(__file__).parents[4] / "contracts" / "capabilities.json"


@cache
def capabilities() -> dict[str, Capability]:
    return CapabilityCatalog.model_validate_json(CATALOG.read_text()).capabilities


def routes_to_all(capability: str) -> bool:
    entry = capabilities().get(capability)
    return entry is not None and entry.routing == "all"
