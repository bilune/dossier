import threading
import time
from collections.abc import Callable
from typing import Any

import httpx
import psycopg
import structlog

from dossier.common import logging, telemetry
from dossier.common.catalog import require_catalogued
from dossier.common.settings import settings
from dossier.connector_sdk.contract import Manifest, RawSink
from dossier.connector_sdk.evidence import S3Sink, s3_client
from dossier.connector_sdk.pg_state import PostgresState
from dossier.connector_sdk.registry import Registry
from dossier.connector_sdk.resilience import Guard
from dossier.connectors.ar_arca.credentials import Credentials
from dossier.connectors.ar_arca.wsaa import WsaaClient
from dossier.connectors.ar_arca_a13.connector import ArcaPadronA13
from dossier.connectors.ar_arca_apoc.connector import ArcaApocrifos
from dossier.connectors.ar_arca_ci.connector import ArcaConstancia
from dossier.connectors.ar_bcra_cdeu.connector import BcraCentralDeudores
from dossier.connectors.ar_igj.connector import InspeccionGeneralJusticia
from dossier.connectors.ar_rns.connector import RegistroNacionalSociedades
from dossier.connectors.sanctions.connector import ar_repet, un_sc_list, us_ofac_sdn
from dossier.connectors.system_echo import SystemEcho
from dossier.connectors.vnd_screening.connector import VendorScreening
from dossier.workers.connector_worker import count_from_zero, run_once
from dossier.workers.health_metrics import HealthGauges
from dossier.workers.mirrors import build_feeds, evidence_sinks, refresh_due

log = structlog.get_logger()
IDLE_SECONDS = 1.0
PROBE_SECONDS = 60.0
MIRROR_CHECK_SECONDS = 300.0


def build_registry(http: httpx.Client) -> Registry:
    config = settings()

    def mirror_connection() -> psycopg.Connection[Any]:
        return psycopg.connect(config.database_url, autocommit=True)

    wsaa = WsaaClient(http, f"{config.sim_url}/arca/wsaa", Credentials.load(config.arca_credentials_dir))
    represented = config.arca_represented_cuit
    registry = Registry(
        [
            SystemEcho(),
            ArcaConstancia(http, f"{config.sim_url}/arca/constancia", wsaa, represented),
            ArcaPadronA13(http, f"{config.sim_url}/arca/a13", wsaa, represented),
            ArcaApocrifos(mirror_connection),
            BcraCentralDeudores(http, f"{config.sim_url}/bcra/CentralDeDeudores/v1.0", represented),
            RegistroNacionalSociedades(mirror_connection),
            InspeccionGeneralJusticia(mirror_connection),
            un_sc_list(mirror_connection),
            us_ofac_sdn(mirror_connection),
            ar_repet(mirror_connection),
            VendorScreening(http, f"{config.sim_url}/vendor/v2", config.vendor_api_key),
        ]
    )
    require_catalogued({c for connector in registry.all() for c in connector.manifest.capabilities})
    return registry


def probe_forever(registry: Registry, database_url: str) -> None:
    """Records every connector's health on a timer, on its own thread and connection so a slow source
    never delays task claims. A failed cycle is logged and retried on the next one."""
    while True:
        try:
            with psycopg.connect(database_url, autocommit=True) as conn:
                guard = Guard(PostgresState(conn))
                while True:
                    for connector in registry.all():
                        guard.probe(connector)
                    time.sleep(PROBE_SECONDS)
        except Exception:
            log.exception("health_probe_failed")
            time.sleep(PROBE_SECONDS)


def refresh_mirrors_forever(
    database_url: str,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    check: Callable[[str], object] | None = None,
) -> None:
    """Keeps the bulk mirrors inside their maximum age, on its own thread and connection. The first
    check waits one period, so a fresh stack's explicit `dossier-mirrors` run never races it, and a
    check that overruns skips the periods it missed instead of replaying them."""
    run = check or check_mirrors
    next_check = clock() + MIRROR_CHECK_SECONDS
    while True:
        sleep(max(0.0, next_check - clock()))
        try:
            run(database_url)
        except Exception:
            log.exception("mirror_schedule_failed")
        next_check = next_period(next_check, clock(), MIRROR_CHECK_SECONDS)


def next_period(previous: float, now: float, period: float) -> float:
    """The first tick of the cadence started at `previous` that is still ahead of `now`."""
    missed = max(0, int((now - previous) // period))
    return previous + (missed + 1) * period


def check_mirrors(database_url: str) -> None:
    with httpx.Client(timeout=10) as http, psycopg.connect(database_url, autocommit=True) as conn:
        refresh_due(conn, build_feeds(http), evidence_sinks())


def main() -> None:
    config = settings()
    logging.configure()
    telemetry.configure("dossier-worker", config.otel_endpoint)
    with (
        httpx.Client(timeout=10) as http,
        psycopg.connect(config.database_url, autocommit=True) as conn,
        psycopg.connect(config.database_url, autocommit=True) as state_conn,
    ):
        registry, guard = build_registry(http), Guard(PostgresState(state_conn))
        evidence = s3_client(config.s3_endpoint, config.s3_access_key, config.s3_secret_key)

        def sinks(manifest: Manifest) -> RawSink:
            return S3Sink(evidence, config.s3_bucket, manifest.name, manifest.version)

        count_from_zero(registry)
        # Prometheus must see the zeros before the first task counts.
        telemetry.flush_metrics()
        HealthGauges(registry, lambda: psycopg.connect(config.database_url, autocommit=True))
        threading.Thread(target=probe_forever, args=(registry, config.database_url), daemon=True).start()
        threading.Thread(target=refresh_mirrors_forever, args=(config.database_url,), daemon=True).start()
        while True:
            if not run_once(conn, registry, guard, sinks):
                time.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    main()
