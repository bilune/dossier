"""The synthetic companies behind the documents. Identity, status and registry data come from the
simulator's dataset, so a document and the source it is checked against agree unless a scenario says
otherwise; this module adds what only documents carry: capital, shareholders, officers and powers."""

from dataclasses import dataclass
from datetime import date

from legajo.sim.dataset import PEOPLE, TAXPAYERS, Person
from legajo.sim.registries import COMPANIES, Company

# The date the dataset describes: mandates and powers are in force or expired relative to it.
AS_OF = date(2026, 12, 1)


@dataclass(frozen=True)
class Officer:
    dni: str
    role: str
    mandate_start: date
    mandate_end: date


@dataclass(frozen=True)
class Holding:
    holder: str  # a DNI for a person, a CUIT for a company
    share_class: str
    shares: int


@dataclass(frozen=True)
class Poder:
    granted_on: date
    notary: str
    notary_registry: str
    signed_by: str  # DNI of the officer who granted it for the company
    attorneys: tuple[str, ...]  # DNIs
    powers: tuple[str, ...]  # the powers[].type vocabulary
    acting: str  # indistinta or conjunta
    valid_until: date | None


@dataclass(frozen=True)
class Registration:
    registry: str
    number: str
    registered_on: date


@dataclass(frozen=True)
class CompanyFile:
    cuit: str
    legal_form: str  # SA, SRL or SAS
    jurisdiction: str
    registration: Registration
    purpose: str
    main_activity: str
    capital: int  # pesos
    share_count: int
    mandate_years: int
    representation: str
    meeting_on: date
    officers: tuple[Officer, ...]
    holdings: tuple[Holding, ...]
    poder: Poder | None = None

    @property
    def legal_name(self) -> str:
        return TAXPAYERS[self.cuit].legal_name

    @property
    def registry_record(self) -> Company:
        return next(c for c in COMPANIES if c.cuit == self.cuit)

    @property
    def par_value(self) -> int:
        return self.capital // self.share_count


def person(dni: str) -> Person:
    """The person a DNI belongs to; where a DNI has several keys, its CUIL."""
    keys = sorted((p for p in PEOPLE.values() if p.dni == dni), key=lambda p: p.key_type != "CUIL")
    return keys[0]


IGJ = "Inspección General de Justicia"

FILES = (
    CompanyFile(
        cuit="30799900013",
        legal_form="SRL",
        jurisdiction="Ciudad Autónoma de Buenos Aires",
        registration=Registration(IGJ, "1844201", date(2015, 4, 22)),
        purpose="transporte de cargas por carretera, almacenamiento y distribución de mercaderías",
        main_activity="SERVICIOS DE TRANSPORTE AUTOMOTOR DE CARGAS N.C.P.",
        capital=1_000_000,
        share_count=10_000,
        mandate_years=3,
        representation="los gerentes en forma indistinta",
        meeting_on=date(2024, 5, 10),
        officers=(
            Officer("90000001", "SOCIO GERENTE", date(2024, 5, 10), date(2027, 5, 10)),
            Officer("90000002", "SOCIO GERENTE", date(2024, 5, 10), date(2027, 5, 10)),
        ),
        holdings=(Holding("90000001", "ORDINARIAS", 6_000), Holding("90000002", "ORDINARIAS", 4_000)),
        poder=Poder(
            granted_on=date(2025, 3, 18),
            notary="MARTA INES LEDESMA",
            notary_registry="1532",
            signed_by="90000001",
            attorneys=("90000007",),
            powers=("administracion", "bancario"),
            acting="indistinta",
            valid_until=date(2027, 6, 30),
        ),
    ),
    CompanyFile(
        cuit="30799900021",
        legal_form="SA",
        jurisdiction="Ciudad Autónoma de Buenos Aires",
        registration=Registration(IGJ, "1795533", date(2009, 9, 1)),
        purpose="elaboración, fraccionamiento y comercialización de productos alimenticios",
        main_activity="ELABORACION DE PRODUCTOS ALIMENTICIOS N.C.P.",
        capital=12_000_000,
        share_count=120_000,
        mandate_years=3,
        representation="el presidente del directorio",
        meeting_on=date(2025, 4, 28),
        officers=(
            Officer("90000006", "PRESIDENTE", date(2025, 4, 28), date(2028, 4, 28)),
            Officer("90000001", "DIRECTOR TITULAR", date(2025, 4, 28), date(2028, 4, 28)),
            Officer("90000004", "DIRECTOR SUPLENTE", date(2025, 4, 28), date(2028, 4, 28)),
        ),
        holdings=(
            Holding("90000006", "CLASE A", 48_000),
            Holding("30799900072", "CLASE B", 42_000),
            Holding("90000001", "CLASE B", 30_000),
        ),
        poder=Poder(
            granted_on=date(2023, 11, 2),
            notary="JORGE ALBERTO PAZ",
            notary_registry="874",
            signed_by="90000006",
            attorneys=("90000004",),
            powers=("bancario",),
            acting="indistinta",
            valid_until=date(2025, 10, 31),
        ),
    ),
    CompanyFile(
        cuit="30799900048",
        legal_form="SAS",
        jurisdiction="Provincia de Buenos Aires",
        registration=Registration("Dirección Provincial de Personas Jurídicas", "145877", date(2019, 2, 11)),
        purpose="reparación y mantenimiento de maquinaria industrial",
        main_activity="REPARACION Y MANTENIMIENTO DE MAQUINARIA DE USO GENERAL",
        capital=100_000,
        share_count=100_000,
        mandate_years=3,
        representation="el administrador titular",
        meeting_on=date(2021, 3, 15),
        officers=(
            Officer("90000008", "ADMINISTRADOR TITULAR", date(2021, 3, 15), date(2024, 3, 15)),
            Officer("90000007", "ADMINISTRADOR SUPLENTE", date(2021, 3, 15), date(2024, 3, 15)),
        ),
        # The register lists 90,000 of the 100,000 shares: the gap a validator must report.
        holdings=(Holding("90000008", "ORDINARIAS", 60_000), Holding("90000007", "ORDINARIAS", 30_000)),
    ),
    CompanyFile(
        cuit="30799900064",
        legal_form="SA",
        jurisdiction="Ciudad Autónoma de Buenos Aires",
        registration=Registration(IGJ, "1990127", date(2024, 12, 3)),
        purpose="servicios de consultoría administrativa y gestión de cobranzas",
        main_activity="SERVICIOS DE ASESORAMIENTO, DIRECCION Y GESTION EMPRESARIAL",
        capital=30_000_000,
        share_count=30_000,
        mandate_years=3,
        representation="el presidente del directorio",
        meeting_on=date(2024, 12, 3),
        officers=(Officer("90000005", "PRESIDENTE", date(2024, 12, 3), date(2027, 12, 3)),),
        holdings=(Holding("90000005", "ORDINARIAS", 27_000), Holding("90000003", "ORDINARIAS", 3_000)),
    ),
    CompanyFile(
        cuit="30799900072",
        legal_form="SA",
        jurisdiction="Provincia de Mendoza",
        registration=Registration("Dirección de Personas Jurídicas de Mendoza", "4521", date(2011, 7, 19)),
        purpose="exploración y explotación de yacimientos mineros",
        main_activity="EXTRACCION DE MINERALES METALIFEROS NO FERROSOS",
        capital=50_000_000,
        share_count=50_000,
        mandate_years=3,
        representation="el presidente del directorio",
        meeting_on=date(2024, 8, 12),
        officers=(
            Officer("90000002", "PRESIDENTE", date(2024, 8, 12), date(2027, 8, 12)),
            Officer("90000004", "DIRECTOR SUPLENTE", date(2024, 8, 12), date(2027, 8, 12)),
        ),
        holdings=(Holding("90000002", "ORDINARIAS", 35_000), Holding("90000006", "ORDINARIAS", 15_000)),
        poder=Poder(
            granted_on=date(2024, 9, 5),
            notary="SILVINA ROMERO",
            notary_registry="211",
            signed_by="90000002",
            attorneys=("90000007",),
            powers=("judicial", "administracion"),
            acting="indistinta",
            valid_until=None,
        ),
    ),
)

FILES_BY_CUIT = {f.cuit: f for f in FILES}
