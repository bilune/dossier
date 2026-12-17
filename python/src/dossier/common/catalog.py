"""The capability catalog (`contracts/capabilities.json`): what each capability answers and how
connectors are routed for it."""

from functools import cache
from pathlib import Path

from dossier.common.settings import settings
from dossier.contracts.capability_catalog import Capability, CapabilityCatalog

# The worker runs from the repository checkout; DOSSIER_CAPABILITY_CATALOG points elsewhere.
REPOSITORY_CATALOG = Path(__file__).parents[4] / "contracts" / "capabilities.json"


@cache
def capabilities() -> dict[str, Capability]:
    path = settings().capability_catalog or REPOSITORY_CATALOG
    return CapabilityCatalog.model_validate_json(path.read_text()).capabilities


class CatalogError(Exception):
    pass


def require_catalogued(registered: set[str]) -> None:
    """A capability missing from the catalog would silently route `first`, so a screening could
    clear a name after asking one list; the worker refuses to start instead."""
    missing = registered - capabilities().keys()
    if missing:
        raise CatalogError(f"capabilities missing from the catalog: {', '.join(sorted(missing))}")


def routes_to_all(capability: str) -> bool:
    return capabilities()[capability].routing == "all"
