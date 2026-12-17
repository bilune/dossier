import uvicorn
from cryptography import x509

from dossier.common import logging
from dossier.common.settings import settings
from dossier.sim.app import create_app
from dossier.sim.wsaa import fingerprint

PORT = 8090


def main() -> None:
    logging.configure()
    certificate = x509.load_pem_x509_certificate((settings().arca_credentials_dir / "cert.pem").read_bytes())
    # Access logs would carry CUITs from request paths past the log redactor.
    uvicorn.run(create_app({fingerprint(certificate)}), host="127.0.0.1", port=PORT, access_log=False)


if __name__ == "__main__":
    main()
