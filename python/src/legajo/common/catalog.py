"""The capability catalog (`contracts/capabilities.json`): what each capability answers and how
connectors are routed for it."""

from functools import cache
from pathlib import Path

from legajo.common.settings import settings
from legajo.contracts.capability_catalog import Capability, CapabilityCatalog

# The worker runs from the repository checkout; LEGAJO_CAPABILITY_CATALOG points elsewhere.
REPOSITORY_CATALOG = Path(__file__).parents[4] / "contracts" / "capabilities.json"


@cache
def capabilities() -> dict[str, Capability]:
    path = settings().capability_catalog or REPOSITORY_CATALOG
    return CapabilityCatalog.model_validate_json(path.read_text()).capabilities


def routes_to_all(capability: str) -> bool:
    entry = capabilities().get(capability)
    return entry is not None and entry.routing == "all"
