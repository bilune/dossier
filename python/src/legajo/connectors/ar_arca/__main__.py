"""Writes the development WSAA certificate the connector signs with and the simulator trusts."""

from legajo.common.settings import settings
from legajo.connectors.ar_arca_ci.credentials import generate_development


def main() -> None:
    directory = settings().arca_credentials_dir
    if (directory / "cert.pem").exists():
        print(f"{directory} already holds a development certificate")
        return
    generate_development(directory)
    print(f"wrote a development certificate to {directory}")


if __name__ == "__main__":
    main()
