from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from dossier.common.names import block_keys
from dossier.connector_sdk.mirror import Record

KIND = "entry"


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str  # individual or entity
    names: Sequence[str]  # primary name first, then aliases
    programs: Sequence[str]
    listed_on: str


def records(entries: Sequence[Entry]) -> Iterator[Record]:
    """One record per entry and block key of any of its names, so a lookup fetches only the entries
    that share a block with the screened name."""
    for entry in entries:
        data = {
            "id": entry.id,
            "kind": entry.kind,
            "names": list(entry.names),
            "programs": list(entry.programs),
            "listed_on": entry.listed_on,
        }
        for key in sorted({k for name in entry.names for k in block_keys(name)}):
            yield Record(KIND, key, data)
