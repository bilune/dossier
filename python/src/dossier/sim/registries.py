"""Synthetic registry datasets: the Registro Nacional de Sociedades and the IGJ entities and
authorities, published as on the national open-data portal."""

import csv
import io
import zipfile
from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    cuit: str
    name: str
    company_type: str
    incorporated_at: str
    registration_number: str
    fiscal_address: tuple[str, str, str, str]  # street and number, city, province, postcode
    fiscal_address_status: str
    legal_address: tuple[str, str, str, str]


@dataclass(frozen=True)
class Authority:
    correlativo: str
    name: str
    role: str
    document_number: str


RNS_MODIFIED = "2026-11-20T09:12:44"
IGJ_MODIFIED = "2026-12-04T15:30:02"

COMPANIES = (
    Company(
        "30799900013",
        "PAMPA SUR LOGISTICA S.R.L.",
        "SOCIEDAD DE RESPONSABILIDAD LIMITADA",
        "2015-04-22 00:00:00",
        "1844201",
        ("AV CORRIENTES 1234", "CIUDAD AUTONOMA BUENOS AIRES", "CIUDAD AUTONOMA BUENOS AIRES", "1043"),
        "CONFIRMADO",
        ("AV CORRIENTES 1234", "CIUDAD AUTONOMA BUENOS AIRES", "CIUDAD AUTONOMA BUENOS AIRES", "1043"),
    ),
    Company(
        "30799900021",
        "RIO CLARO ALIMENTOS S.A.",
        "SOCIEDAD ANONIMA",
        "2009-09-01 00:00:00",
        "1795533",
        ("RUTA 5 KM 112", "MERCEDES", "BUENOS AIRES", "6600"),
        "CONFIRMADO",
        ("TUCUMAN 540", "CIUDAD AUTONOMA BUENOS AIRES", "CIUDAD AUTONOMA BUENOS AIRES", "1049"),
    ),
    Company(
        "30799900048",
        "TALLERES DEL OESTE S.A.S.",
        "SOCIEDAD POR ACCIONES SIMPLIFICADA",
        "2019-02-11 00:00:00",
        "",
        ("CALLE 9 N 870", "LA PLATA", "BUENOS AIRES", "1900"),
        "CONFIRMADO",
        ("CALLE 9 N 870", "LA PLATA", "BUENOS AIRES", "1900"),
    ),
    Company(
        "30799900064",
        "LITORAL FACTURACION S.A.",
        "SOCIEDAD ANONIMA",
        "2024-12-03 00:00:00",
        "1990127",
        ("LAVALLE 3300 PISO 9", "CIUDAD AUTONOMA BUENOS AIRES", "CIUDAD AUTONOMA BUENOS AIRES", "1190"),
        "INEXISTENTE - DESCONOCIDO",
        ("LAVALLE 3300 PISO 9", "CIUDAD AUTONOMA BUENOS AIRES", "CIUDAD AUTONOMA BUENOS AIRES", "1190"),
    ),
    Company(
        "30799900072",
        "ANDES MINERA DEL SUR S.A.",
        "SOCIEDAD ANONIMA",
        "2011-07-19 00:00:00",
        "",
        ("SAN MARTIN 1020", "MENDOZA", "MENDOZA", "5500"),
        "CONFIRMADO",
        ("SAN MARTIN 1020", "MENDOZA", "MENDOZA", "5500"),
    ),
)

# IGJ registers companies seated in the City of Buenos Aires; the others are provincial.
IGJ_ENTITIES = {"1844201": "30799900013", "1795533": "30799900021", "1990127": "30799900064"}

AUTHORITIES = (
    Authority("1844201", "PEREYRA JUAN CARLOS", "SOCIO GERENTE", "90000001"),
    Authority("1844201", "GOMEZ MARIA LAURA", "SOCIO GERENTE", "90000002"),
    Authority("1795533", "QUIROGA ANA BELEN", "PRESIDENTE", "90000006"),
    Authority("1795533", "PEREYRA JUAN CARLOS", "DIRECTOR TITULAR", "90000001"),
    Authority("1795533", "IBARRA LUCIA FERNANDA", "DIRECTOR SUPLENTE", "90000004"),
    Authority("1990127", "SOSA HECTOR DANIEL", "PRESIDENTE", "90000005"),
)

RNS_COLUMNS = [
    "cuit",
    "razon_social",
    "fecha_hora_contrato_social",
    "tipo_societario",
    "numero_inscripcion",
    "dom_fiscal_calle",
    "dom_fiscal_localidad",
    "dom_fiscal_provincia",
    "dom_fiscal_cp",
    "dom_fiscal_estado_domicilio",
    "dom_legal_calle",
    "dom_legal_localidad",
    "dom_legal_provincia",
    "dom_legal_cp",
]


def rns_csv() -> bytes:
    rows = [
        [
            c.cuit,
            c.name,
            c.incorporated_at,
            c.company_type,
            c.registration_number,
            *c.fiscal_address,
            c.fiscal_address_status,
            *c.legal_address,
        ]
        for c in COMPANIES
    ]
    return _csv(RNS_COLUMNS, rows)


def igj_zip() -> bytes:
    by_cuit = {c.cuit: c for c in COMPANIES}
    entities = [
        [correlativo, by_cuit[cuit].company_type, by_cuit[cuit].name, cuit]
        for correlativo, cuit in IGJ_ENTITIES.items()
    ]
    authorities = [[a.correlativo, a.name, a.role, "DNI", a.document_number] for a in AUTHORITIES]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        # Fixed timestamps keep the archive byte-identical between downloads.
        for name, content in (
            (
                "entidades.csv",
                _csv(["numero_correlativo", "tipo_societario", "razon_social", "cuit"], entities),
            ),
            (
                "autoridades.csv",
                _csv(
                    [
                        "numero_correlativo",
                        "apellido_nombre",
                        "tipo_administrador",
                        "tipo_documento",
                        "numero_documento",
                    ],
                    authorities,
                ),
            ),
        ):
            archive.writestr(zipfile.ZipInfo(name, date_time=(2026, 12, 4, 0, 0, 0)), content)
    return buffer.getvalue()


def _csv(header: list[str], rows: list[list[str]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue().encode()
