from collections.abc import Iterable

from dossier.connector_sdk.contract import Authority, Connector, ResultScope


class RegistryError(ValueError):
    pass


class Registry:
    """Maps capability and country to connectors, authoritative ones first."""

    def __init__(self, connectors: Iterable[Connector]) -> None:
        self._connectors: list[Connector] = []
        for connector in connectors:
            self.register(connector)

    def register(self, connector: Connector) -> None:
        manifest = connector.manifest
        try:
            ResultScope(manifest.result_scope)
        except ValueError:
            raise RegistryError(f"{manifest.name}: unknown result_scope {manifest.result_scope!r}") from None
        if any(c.manifest.name == manifest.name for c in self._connectors):
            raise RegistryError(f"{manifest.name}: already registered")
        self._connectors.append(connector)

    def all(self) -> list[Connector]:
        return list(self._connectors)

    def for_capability(self, capability: str, country: str) -> list[Connector]:
        matches = [
            c
            for c in self._connectors
            if capability in c.manifest.capabilities and c.manifest.country in (country, "*")
        ]
        return sorted(matches, key=lambda c: c.manifest.authority is not Authority.AUTHORITATIVE)
