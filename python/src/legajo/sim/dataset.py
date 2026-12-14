"""The synthetic world every simulated source serves. CUIT bodies 30-7999xxxx are reserved for
synthetic companies and DNIs 90.000.0xx for synthetic people, so they are recognizable and unlikely to
match real records. Sources disagree only where a scenario needs them to."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Taxpayer:
    cuit: str
    legal_name: str
    status: str  # ARCA estadoClave
    person_type: str  # FISICA or JURIDICA


@dataclass(frozen=True)
class Person:
    cuil: str
    dni: str
    first_name: str
    last_name: str
    status: str  # ARCA estadoClave
    birth_date: str
    deceased_on: str | None = None
    key_type: str = "CUIL"  # ARCA tipoClave


TAXPAYERS = {
    t.cuit: t
    for t in (
        Taxpayer("30799900013", "PAMPA SUR LOGISTICA S.R.L.", "ACTIVO", "JURIDICA"),
        Taxpayer("30799900021", "RIO CLARO ALIMENTOS S.A.", "ACTIVO", "JURIDICA"),
        Taxpayer("30799900048", "TALLERES DEL OESTE S.A.S.", "INACTIVO", "JURIDICA"),
        Taxpayer("30799900064", "LITORAL FACTURACION S.A.", "ACTIVO", "JURIDICA"),
        Taxpayer("30799900072", "ANDES MINERA DEL SUR S.A.", "ACTIVO", "JURIDICA"),
    )
}

PEOPLE = {
    p.cuil: p
    for p in (
        Person("20900000015", "90000001", "JUAN CARLOS", "PEREYRA", "ACTIVO", "1975-03-14"),
        Person("27900000028", "90000002", "MARIA LAURA", "GOMEZ", "ACTIVO", "1968-11-02"),
        Person(
            "20900000031", "90000003", "ROBERTO ESTEBAN", "ACOSTA", "INACTIVO", "1950-01-09", "2025-08-30"
        ),
        Person("27900000044", "90000004", "LUCIA FERNANDA", "IBARRA", "ACTIVO", "1990-06-21"),
        Person("20900000058", "90000005", "HECTOR DANIEL", "SOSA", "ACTIVO", "1972-04-17"),
        Person("27900000060", "90000006", "ANA BELEN", "QUIROGA", "ACTIVO", "1985-09-30"),
        Person("20900000074", "90000007", "PABLO MARTIN", "ROLDAN", "ACTIVO", "1979-12-05"),
        # One DNI, two keys: a CUIL and the CUIT issued later for the same person.
        Person("20900000082", "90000008", "SERGIO ANDRES", "VILLALBA", "INACTIVO", "1966-02-11"),
        Person(
            "23900000081", "90000008", "SERGIO ANDRES", "VILLALBA", "ACTIVO", "1966-02-11", key_type="CUIT"
        ),
    )
}


@dataclass(frozen=True)
class Apocrifo:
    cuit: str
    name: str
    flagged_on: str
    published_on: str


APOCRIFOS = (
    Apocrifo("30799900064", "LITORAL FACTURACION S.A.", "2026-06-02", "2026-06-10"),
    Apocrifo("20900000058", "SOSA HECTOR DANIEL", "2025-11-18", "2025-11-25"),
)
