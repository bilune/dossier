import uvicorn

from legajo.common import logging, telemetry
from legajo.common.settings import settings
from legajo.docpipe.app import default_app

PORT = 8091


def main() -> None:
    logging.configure()
    telemetry.configure("legajo-docpipe", settings().otel_endpoint)
    uvicorn.run(default_app(), host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
