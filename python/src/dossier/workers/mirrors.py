"""Mirror refresh: `dossier-mirrors [source ...]` refreshes the named mirrors, or all of them, and exits
non-zero when any refresh failed; the worker calls `refresh_due` on a timer. A failed source keeps
serving its previous load."""

import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import psycopg
import structlog

from dossier.common import logging
from dossier.common.settings import settings
from dossier.connector_sdk.contract import RawSink
from dossier.connector_sdk.evidence import S3Sink, s3_client
from dossier.connector_sdk.mirror import Feed, RefreshInProgressError, refresh
from dossier.connectors.ar_arca.credentials import Credentials
from dossier.connectors.ar_arca.wsaa import WsaaClient
from dossier.connectors.ar_arca_apoc.connector import MAX_AGE as APOC_MAX_AGE
from dossier.connectors.ar_arca_apoc.feed import SOURCE as ARCA_APOC
from dossier.connectors.ar_arca_apoc.feed import ApocFeed
from dossier.connectors.ar_igj.connector import MAX_AGE as IGJ_MAX_AGE
from dossier.connectors.ar_igj.feed import SOURCE as IGJ
from dossier.connectors.ar_igj.feed import IgjFeed
from dossier.connectors.ar_rns.connector import MAX_AGE as RNS_MAX_AGE
from dossier.connectors.ar_rns.feed import SOURCE as RNS
from dossier.connectors.ar_rns.feed import RnsFeed
from dossier.connectors.sanctions.connector import MAX_AGE as SANCTIONS_MAX_AGE
from dossier.connectors.sanctions.feeds import OfacSdnFeed, RepetFeed, UnConsolidatedFeed

log = structlog.get_logger()

# A quarter of each connector's maximum age, so three failed cycles still leave the mirror fresh.
REFRESH_EVERY: Mapping[str, timedelta] = {
    ARCA_APOC: APOC_MAX_AGE / 4,
    RNS: RNS_MAX_AGE / 4,
    IGJ: IGJ_MAX_AGE / 4,
    UnConsolidatedFeed.source: SANCTIONS_MAX_AGE / 4,
    OfacSdnFeed.source: SANCTIONS_MAX_AGE / 4,
    RepetFeed.source: SANCTIONS_MAX_AGE / 4,
}
CURRENT_FINISHED_AT = """
SELECT l.finished_at FROM mirror_current c JOIN mirror_loads l ON l.id = c.load_id WHERE c.source = %s
"""


def build_feeds(http: httpx.Client) -> dict[str, Callable[[], Feed]]:
    """Feed factories by source, so a refresh of some sources never needs another's credentials."""
    config = settings()
    portal = f"{config.sim_url}/datos"

    def apoc() -> Feed:
        wsaa = WsaaClient(http, f"{config.sim_url}/arca/wsaa", Credentials.load(config.arca_credentials_dir))
        return ApocFeed(http, f"{config.sim_url}/arca/apoc", wsaa, config.arca_represented_cuit)

    return {
        ARCA_APOC: apoc,
        RNS: lambda: RnsFeed(http, portal),
        IGJ: lambda: IgjFeed(http, portal),
        UnConsolidatedFeed.source: lambda: UnConsolidatedFeed(http, f"{config.sim_url}/un/consolidated.xml"),
        OfacSdnFeed.source: lambda: OfacSdnFeed(http, f"{config.sim_url}/ofac/sdn.csv"),
        RepetFeed.source: lambda: RepetFeed(http, f"{config.sim_url}/repet/listado"),
    }


def refresh_one(
    conn: psycopg.Connection[Any], build: Callable[[], Feed], sinks: Callable[[Feed], RawSink]
) -> int:
    feed = build()
    load_id = refresh(conn, feed, sinks(feed))
    log.info("mirror_refreshed", source=feed.source, load_id=load_id)
    return load_id


def is_due(conn: psycopg.Connection[Any], source: str, now: datetime) -> bool:
    row = conn.execute(CURRENT_FINISHED_AT, (source,)).fetchone()
    return row is None or now - row[0] >= REFRESH_EVERY[source]


def refresh_due(
    conn: psycopg.Connection[Any],
    feeds: Mapping[str, Callable[[], Feed]],
    sinks: Callable[[Feed], RawSink],
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Iterable[str]:
    """Refreshes every mirror whose current load is missing or older than its interval; returns the
    sources it refreshed. A failure is logged and left for the next call."""
    refreshed: list[str] = []
    for source, build in feeds.items():
        if not is_due(conn, source, now()):
            continue
        try:
            refresh_one(conn, build, sinks)
            refreshed.append(source)
        except RefreshInProgressError:
            log.info("mirror_refresh_skipped", source=source)
        except Exception:
            log.exception("mirror_refresh_failed", source=source)
    return refreshed


def evidence_sinks() -> Callable[[Feed], RawSink]:
    config = settings()
    evidence = s3_client(config.s3_endpoint, config.s3_access_key, config.s3_secret_key)
    return lambda feed: S3Sink(evidence, config.s3_bucket, feed.source, feed.version)


def main(argv: Sequence[str] = sys.argv[1:]) -> int:
    config = settings()
    logging.configure()
    sinks = evidence_sinks()
    failed = False
    with httpx.Client(timeout=10) as http, psycopg.connect(config.database_url, autocommit=True) as conn:
        feeds = build_feeds(http)
        unknown = set(argv) - set(feeds)
        if unknown:
            log.error("unknown_mirrors", sources=sorted(unknown))
            return 2
        for source, build in feeds.items():
            if argv and source not in argv:
                continue
            try:
                refresh_one(conn, build, sinks)
            except Exception:
                log.exception("mirror_refresh_failed", source=source)
                failed = True
    return 1 if failed else 0


def cli() -> None:
    sys.exit(main())


if __name__ == "__main__":
    cli()
