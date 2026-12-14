import uvicorn
from cryptography import x509

from legajo.common import logging
from legajo.common.settings import settings
from legajo.sim.app import create_app
from legajo.sim.wsaa import fingerprint

PORT = 8090


def main() -> None:
    logging.configure()
    certificate = x509.load_pem_x509_certificate((settings().arca_credentials_dir / "cert.pem").read_bytes())
    uvicorn.run(create_app({fingerprint(certificate)}), host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
