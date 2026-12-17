import uvicorn

from dossier.common import logging, telemetry
from dossier.common.settings import settings
from dossier.docpipe.app import default_app

PORT = 8091


def main() -> None:
    logging.configure()
    telemetry.configure("dossier-docpipe", settings().otel_endpoint)
    uvicorn.run(default_app(), host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
