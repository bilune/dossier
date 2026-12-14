"""Local mirrors of bulk sources. A feed downloads a whole list; `refresh` stores the file as
evidence, loads its records under a new load and swaps the source's current-load pointer in one
transaction. Lookups join through the pointer in one statement, so they see one load or the other,
never a mix."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

import psycopg
from psycopg.types.json import Jsonb

from legajo.connector_sdk.contract import Fact, Health, Outcome, RawSink, Result, Snapshot

MIRROR_EMPTY = "mirror_empty"
MIRROR_STALE = "mirror_stale"
# Superseded loads kept after a swap, for investigating what an older answer saw.
KEEP_PREVIOUS = 1


@dataclass(frozen=True)
class Record:
    kind: str
    key: str
    data: Mapping[str, Any]


@dataclass(frozen=True)
class Download:
    payload: bytes
    operation: str
    content_type: str
    # The date the publisher stamps on the dataset; the download date when it has none.
    source_date: date


class Feed(Protocol):
    source: str
    version: str

    def download(self) -> Download: ...

    def parse(self, download: Download) -> Iterable[Record]: ...


@dataclass(frozen=True)
class Load:
    id: int
    snapshot: Snapshot
    source_date: date
    finished_at: datetime


START = "INSERT INTO mirror_loads (source, started_at) VALUES (%s, now()) RETURNING id"
FAIL = "UPDATE mirror_loads SET status = 'failed', error = %s, finished_at = now() WHERE id = %s"
INSERT_RECORD = "INSERT INTO mirror_records (load_id, kind, key, data) VALUES (%s, %s, %s, %s)"
READY = """
UPDATE mirror_loads
SET status = 'ready', snapshot_sha256 = %(sha256)s, snapshot_operation = %(operation)s,
    snapshot_content_type = %(content_type)s, snapshot_blob_key = %(blob_key)s,
    connector_version = %(version)s, fetched_at = %(fetched_at)s, source_date = %(source_date)s,
    record_count = %(count)s, finished_at = now()
WHERE id = %(id)s
"""
SWAP = """
INSERT INTO mirror_current (source, load_id, swapped_at) VALUES (%(source)s, %(id)s, now())
ON CONFLICT (source) DO UPDATE SET load_id = EXCLUDED.load_id, swapped_at = EXCLUDED.swapped_at
"""
PRUNE = """
DELETE FROM mirror_loads
WHERE source = %(source)s AND status = 'ready' AND id <> %(id)s
  AND id NOT IN (
    SELECT id FROM mirror_loads WHERE source = %(source)s AND status = 'ready' AND id <> %(id)s
    ORDER BY id DESC LIMIT %(keep)s
  )
"""
CURRENT = """
SELECT l.id, l.snapshot_sha256, l.snapshot_operation, l.snapshot_content_type, l.snapshot_blob_key,
       l.connector_version, l.fetched_at, l.source_date, l.finished_at
FROM mirror_current c JOIN mirror_loads l ON l.id = c.load_id
WHERE c.source = %s
"""
FIND = """
SELECT l.id, l.snapshot_sha256, l.snapshot_operation, l.snapshot_content_type, l.snapshot_blob_key,
       l.connector_version, l.fetched_at, l.source_date, l.finished_at, r.data
FROM mirror_current c
JOIN mirror_loads l ON l.id = c.load_id
LEFT JOIN mirror_records r ON r.load_id = l.id AND r.kind = %s AND r.key = ANY(%s)
WHERE c.source = %s
"""


def refresh(conn: psycopg.Connection[Any], feed: Feed, sink: RawSink) -> int:
    """Loads a new copy of the feed's list and makes it current; returns the load id. On any failure
    the load is recorded as failed, the current load stays, and the error propagates."""
    with conn.transaction():
        load_id: int = _one(conn.execute(START, (feed.source,)))[0]
    try:
        download = feed.download()
        records = list(feed.parse(download))
        snapshot = sink.put(download.payload, download.operation, download.content_type)
        with conn.transaction():
            with conn.cursor() as cursor:
                cursor.executemany(INSERT_RECORD, [(load_id, r.kind, r.key, Jsonb(r.data)) for r in records])
            conn.execute(
                READY,
                {
                    "id": load_id,
                    "sha256": snapshot.sha256,
                    "operation": snapshot.operation,
                    "content_type": snapshot.content_type,
                    "blob_key": snapshot.blob_key,
                    "version": snapshot.connector_version,
                    "fetched_at": snapshot.fetched_at,
                    "source_date": download.source_date,
                    "count": len(records),
                },
            )
            conn.execute(SWAP, {"source": feed.source, "id": load_id})
            conn.execute(PRUNE, {"source": feed.source, "id": load_id, "keep": KEEP_PREVIOUS})
    except Exception as error:
        with conn.transaction():
            conn.execute(FAIL, (f"{type(error).__name__}: {error}"[:500], load_id))
        raise
    return load_id


def current(conn: psycopg.Connection[Any], source: str) -> Load | None:
    row = conn.execute(CURRENT, (source,)).fetchone()
    return _load(row) if row else None


def find(
    conn: psycopg.Connection[Any], source: str, kind: str, keys: Sequence[str]
) -> tuple[Load | None, list[dict[str, Any]]]:
    """The current load and the records of `kind` under any of `keys`, read in one statement."""
    rows = conn.execute(FIND, (kind, list(keys), source)).fetchall()
    if not rows:
        return None, []
    return _load(rows[0]), [row[-1] for row in rows if row[-1] is not None]


class Mirror:
    """Lookup side of a mirror for connectors: refuses empty or stale mirrors, cites the list file."""

    def __init__(self, conn: psycopg.Connection[Any], source: str, max_age: timedelta) -> None:
        self._conn, self.source, self._max_age = conn, source, max_age

    def lookup(
        self, kind: str, keys: Sequence[str], answer: Callable[[Load, list[dict[str, Any]]], Sequence[Fact]]
    ) -> Result:
        load, records = find(self._conn, self.source, kind, keys)
        if refusal := self._refusal(load):
            return refusal
        assert load is not None
        facts = [_cite(fact, load) for fact in answer(load, records)]
        return Result(Outcome.OK, facts=facts, snapshots=[load.snapshot])

    def probe(self) -> Health:
        load = current(self._conn, self.source)
        refusal = self._refusal(load)
        detail = refusal.error_detail if refusal else f"load {load.id if load else '-'}"
        return Health(refusal is None, 0, detail or "")

    def _refusal(self, load: Load | None) -> Result | None:
        if load is None:
            return Result(Outcome.UNAVAILABLE, error_detail=MIRROR_EMPTY)
        if datetime.now(UTC) - load.finished_at > self._max_age:
            return Result(Outcome.UNAVAILABLE, error_detail=MIRROR_STALE)
        return None


def _cite(fact: Fact, load: Load) -> Fact:
    ext = {**fact.country_ext, "source_date": load.source_date.isoformat()}
    return Fact(fact.subject, fact.field, fact.value, load.snapshot.sha256, ext, fact.confidence)


def _load(row: tuple[Any, ...]) -> Load:
    load_id, sha256, operation, content_type, blob_key, version, fetched_at, source_date, finished_at = row[
        :9
    ]
    return Load(
        load_id,
        Snapshot(sha256, operation, content_type, fetched_at, version, blob_key),
        source_date,
        finished_at,
    )


def _one(cursor: psycopg.Cursor[Any]) -> tuple[Any, ...]:
    row = cursor.fetchone()
    assert row is not None
    return row
