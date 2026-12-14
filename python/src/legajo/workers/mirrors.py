"""Mirror refresh job: `legajo-mirrors [source ...]` refreshes the named mirrors, or all of them.
Exits non-zero when any refresh failed; a failed source keeps serving its previous load."""

import sys
from collections.abc import Sequence

import httpx
import psycopg
import structlog

from legajo.common import logging
from legajo.common.settings import settings
from legajo.connector_sdk.evidence import S3Sink, s3_client
from legajo.connector_sdk.mirror import Feed, refresh
from legajo.connectors.ar_arca.credentials import Credentials
from legajo.connectors.ar_arca.wsaa import WsaaClient
from legajo.connectors.ar_arca_apoc.feed import ApocFeed
from legajo.connectors.ar_igj.feed import IgjFeed
from legajo.connectors.ar_rns.feed import RnsFeed

log = structlog.get_logger()


def build_feeds(http: httpx.Client) -> list[Feed]:
    config = settings()
    wsaa = WsaaClient(http, f"{config.sim_url}/arca/wsaa", Credentials.load(config.arca_credentials_dir))
    portal = f"{config.sim_url}/datos"
    return [
        ApocFeed(http, f"{config.sim_url}/arca/apoc", wsaa, config.arca_represented_cuit),
        RnsFeed(http, portal),
        IgjFeed(http, portal),
    ]


def main(argv: Sequence[str] = sys.argv[1:]) -> int:
    config = settings()
    logging.configure()
    evidence = s3_client(config.s3_endpoint, config.s3_access_key, config.s3_secret_key)
    failed = False
    with httpx.Client(timeout=10) as http, psycopg.connect(config.database_url, autocommit=True) as conn:
        feeds = build_feeds(http)
        unknown = set(argv) - {feed.source for feed in feeds}
        if unknown:
            log.error("unknown_mirrors", sources=sorted(unknown))
            return 2
        for feed in feeds:
            if argv and feed.source not in argv:
                continue
            try:
                load_id = refresh(conn, feed, S3Sink(evidence, config.s3_bucket, feed.source, feed.version))
                log.info("mirror_refreshed", source=feed.source, load_id=load_id)
            except Exception:
                log.exception("mirror_refresh_failed", source=feed.source)
                failed = True
    return 1 if failed else 0


def cli() -> None:
    sys.exit(main())


if __name__ == "__main__":
    cli()
