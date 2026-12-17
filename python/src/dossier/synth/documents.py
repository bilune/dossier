"""Synthetic documents and their labels. Each type has two wordings, chosen by position, so an
extractor cannot rely on one layout. Labels hold the true values in canonical form: ISO dates, plain
digits for identifiers, integers for amounts and share counts."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from dossier.common.dni import DniBarcode
from dossier.sim.dataset import TAXPAYERS
from dossier.synth.render import (
    MONTHS,
    Sheet,
    amount,
    card_date,
    formatted_cuit,
    formatted_dni,
    long_date,
    scan,
    slash_date,
)
from dossier.synth.world import FILES, CompanyFile, Holding, person

LEGAL_FORMS = {
    "SA": "SOCIEDAD ANONIMA",
    "SRL": "SOCIEDAD DE RESPONSABILIDAD LIMITADA",
    "SAS": "SOCIEDAD POR ACCIONES SIMPLIFICADA",
}
POWER_WORDING = {
    "administracion": "actos de administración",
    "disposicion": "actos de disposición",
    "bancario": "abrir y operar cuentas bancarias",
    "judicial": "representación en juicio",
    "general_amplio": "poder general amplio",
}
CONSTANCIA_ISSUED_ON = date(2026, 11, 25)
DNI_VALID_YEARS = 15


@dataclass(frozen=True)
class Document:
    doc_id: str
    label: dict[str, Any]
    pdf: bytes


def full_name(dni: str) -> str:
    p = person(dni)
    return f"{p.first_name} {p.last_name}"


def address(parts: tuple[str, str, str, str]) -> str:
    return f"{parts[0]}, {parts[1]}"


def units(company: CompanyFile) -> str:
    return "cuotas" if company.legal_form == "SRL" else "acciones"


def constancia(company: CompanyFile, variant: int) -> Document:
    status = TAXPAYERS[company.cuit].status
    fiscal_address = address(company.registry_record.fiscal_address)
    label = {
        "cuit": company.cuit,
        "legal_name": company.legal_name,
        "legal_form": company.legal_form,
        "tax_status": status,
        "fiscal_address": fiscal_address,
        "main_activity": company.main_activity,
        "issued_on": CONSTANCIA_ISSUED_ON.isoformat(),
    }
    sheet = Sheet("CONSTANCIA DE INSCRIPCIÓN")
    if variant == 0:
        sheet.lines(
            f"CUIT: {formatted_cuit(company.cuit)}",
            f"Denominación: {company.legal_name}",
            f"Forma jurídica: {LEGAL_FORMS[company.legal_form]}",
            f"Estado de la clave: {status}",
        )
        sheet.paragraph(f"Domicilio fiscal: {fiscal_address}")
        sheet.paragraph(f"Actividad principal: {company.main_activity}")
        sheet.lines(f"Fecha de emisión: {slash_date(CONSTANCIA_ISSUED_ON)}")
    else:
        sheet.paragraph(
            f"La Agencia de Recaudación y Control Aduanero certifica que {company.legal_name}, "
            f"CUIT {formatted_cuit(company.cuit)}, forma jurídica {LEGAL_FORMS[company.legal_form]}, "
            f"se encuentra inscripta con estado de clave {status}."
        )
        sheet.paragraph(f"Domicilio fiscal: {fiscal_address}.")
        sheet.paragraph(f"Actividad principal: {company.main_activity}")
        sheet.paragraph(f"Constancia emitida el {long_date(CONSTANCIA_ISSUED_ON)}.")
    return Document(
        f"{company.cuit}-constancia",
        {"document_type": "constancia_inscripcion_arca", **label},
        sheet.output(),
    )


def estatuto(company: CompanyFile, variant: int) -> Document:
    legal_address = address(company.registry_record.legal_address)
    registration = company.registration
    label = {
        "legal_name": company.legal_name,
        "legal_form": company.legal_form,
        "legal_address": legal_address,
        "jurisdiction": company.jurisdiction,
        "registry": registration.registry,
        "registration_number": registration.number,
        "registered_on": registration.registered_on.isoformat(),
        "capital_amount": company.capital,
        "share_count": company.share_count,
        "par_value": company.par_value,
        "mandate_years": company.mandate_years,
        "representation": company.representation,
    }
    title = "CONTRATO SOCIAL" if company.legal_form == "SRL" else "ESTATUTO SOCIAL"
    sheet = Sheet(f"{title} DE {company.legal_name}")
    capital = (
        f"El capital social es de $ {amount(company.capital)}, representado por "
        f"{amount(company.share_count)} {units(company)} de valor nominal "
        f"$ {amount(company.par_value)} cada una."
    )
    administration = (
        f"La administración dura {company.mandate_years} ejercicios en sus funciones. "
        f"La representación legal corresponde a {company.representation}."
    )
    if variant == 0:
        sheet.paragraph(
            f"ARTÍCULO PRIMERO. Denominación y domicilio. La sociedad se denomina {company.legal_name} "
            f"y tiene su domicilio legal en {legal_address}."
        )
        sheet.paragraph(f"ARTÍCULO SEGUNDO. Objeto. La sociedad tiene por objeto {company.purpose}.")
        sheet.paragraph(f"ARTÍCULO TERCERO. Capital. {capital}")
        sheet.paragraph(f"ARTÍCULO CUARTO. Administración y representación. {administration}")
    else:
        sheet.paragraph(
            f"PRIMERA: Bajo la denominación {company.legal_name} queda constituida una "
            f"{LEGAL_FORMS[company.legal_form].lower()}, con sede social en {legal_address}."
        )
        sheet.paragraph(f"SEGUNDA: {capital}")
        sheet.paragraph(f"TERCERA: {administration}")
        sheet.paragraph(f"CUARTA: Su objeto es {company.purpose}.")
    sheet.page_break()
    sheet.paragraph(
        f"Inscripción: inscripta en {registration.registry} bajo el número {registration.number} "
        f"el {long_date(registration.registered_on)}."
    )
    sheet.paragraph(f"Jurisdicción: {company.jurisdiction}.")
    return Document(f"{company.cuit}-estatuto", {"document_type": "estatuto", **label}, sheet.output())


def acta(company: CompanyFile, variant: int) -> Document:
    officers = [
        {
            "name": full_name(o.dni),
            "dni": o.dni,
            "role": o.role,
            "mandate_start": o.mandate_start.isoformat(),
            "mandate_end": o.mandate_end.isoformat(),
        }
        for o in company.officers
    ]
    label = {
        "legal_name": company.legal_name,
        "meeting_on": company.meeting_on.isoformat(),
        "officers": officers,
    }
    body = "socios" if company.legal_form == "SRL" else "accionistas"
    sheet = Sheet("ACTA DE DESIGNACIÓN DE AUTORIDADES")
    if variant == 0:
        sheet.paragraph(
            f"A los {company.meeting_on.day} días del mes de {MONTHS[company.meeting_on.month - 1]} de "
            f"{company.meeting_on.year}, "
            f"se reúnen los {body} de {company.legal_name} y resuelven por unanimidad designar a las "
            "siguientes autoridades, quienes aceptan los cargos:"
        )
        for o in company.officers:
            sheet.paragraph(
                f"{o.role}: {full_name(o.dni)}, DNI {formatted_dni(o.dni)}, mandato del "
                f"{slash_date(o.mandate_start)} al {slash_date(o.mandate_end)}."
            )
    else:
        sheet.paragraph(
            f"Fecha de la reunión: {slash_date(company.meeting_on)}. Los {body} de {company.legal_name} "
            "designan a las autoridades que se detallan, que aceptan sus cargos."
        )
        for o in company.officers:
            sheet.lines(
                f"Cargo: {o.role}",
                f"Nombre: {full_name(o.dni)}",
                f"Documento: DNI {formatted_dni(o.dni)}",
                f"Inicio del mandato: {slash_date(o.mandate_start)}",
                f"Vencimiento del mandato: {slash_date(o.mandate_end)}",
            )
    return Document(
        f"{company.cuit}-acta", {"document_type": "acta_designacion_autoridades", **label}, sheet.output()
    )


def holder_label(holding: Holding, total: int) -> dict[str, Any]:
    is_company = holding.holder in TAXPAYERS
    return {
        "name": TAXPAYERS[holding.holder].legal_name if is_company else full_name(holding.holder),
        "id_type": "cuit" if is_company else "dni",
        "id": holding.holder,
        "share_class": holding.share_class,
        "shares": holding.shares,
        "percentage": round(100 * holding.shares / total, 2),
    }


def registro(company: CompanyFile, variant: int) -> Document:
    holders = [holder_label(h, company.share_count) for h in company.holdings]
    label = {"legal_name": company.legal_name, "total_shares": company.share_count, "holders": holders}
    title = "REGISTRO DE CUOTAS SOCIALES" if company.legal_form == "SRL" else "REGISTRO DE ACCIONES"
    sheet = Sheet(f"{title} - {company.legal_name}")
    sheet.paragraph(f"Total de {units(company)} emitidas: {amount(company.share_count)}.")
    for h in holders:
        identifier = (
            f"CUIT {formatted_cuit(h['id'])}" if h["id_type"] == "cuit" else f"DNI {formatted_dni(h['id'])}"
        )
        percentage = f"{h['percentage']:.2f}".replace(".", ",")
        if variant == 0:
            sheet.paragraph(
                f"{h['name']} - {identifier} - {h['share_class']} - {amount(h['shares'])} {units(company)} - "
                f"{percentage} %"
            )
        else:
            sheet.lines(
                f"Titular: {h['name']}",
                f"Documento: {identifier}",
                f"Clase: {h['share_class']}",
                f"Cantidad: {amount(h['shares'])}",
                f"Participación: {percentage} %",
            )
    return Document(
        f"{company.cuit}-registro", {"document_type": "registro_acciones", **label}, sheet.output()
    )


def poder(company: CompanyFile, variant: int) -> Document | None:
    deed = company.poder
    if deed is None:
        return None
    label = {
        "grantor": company.legal_name,
        "grantor_cuit": company.cuit,
        "granted_on": deed.granted_on.isoformat(),
        "notary": deed.notary,
        "notary_registry": deed.notary_registry,
        "signed_by": full_name(deed.signed_by),
        "attorneys": [{"name": full_name(dni), "dni": dni} for dni in deed.attorneys],
        "powers": list(deed.powers),
        "acting": deed.acting,
        "valid_until": deed.valid_until.isoformat() if deed.valid_until else None,
    }
    attorneys = ", ".join(f"{full_name(dni)}, DNI {formatted_dni(dni)}" for dni in deed.attorneys)
    powers = "; ".join(POWER_WORDING[p] for p in deed.powers)
    validity = (
        f"El presente poder tendrá vigencia hasta el {slash_date(deed.valid_until)}."
        if deed.valid_until
        else "El presente poder se otorga por tiempo indeterminado."
    )
    sheet = Sheet("ESCRITURA DE PODER GENERAL")
    if variant == 0:
        sheet.paragraph(
            f"El {long_date(deed.granted_on)}, ante mí, {deed.notary}, escribano titular del registro "
            f"notarial {deed.notary_registry}, comparece {full_name(deed.signed_by)}, "
            f"DNI {formatted_dni(deed.signed_by)}, en nombre y representación de {company.legal_name}, "
            f"CUIT {formatted_cuit(company.cuit)}, y dice que otorga poder "
            f"a favor de {attorneys}, para que actúe en forma {deed.acting}."
        )
        sheet.paragraph(f"Facultades: {powers}.")
        sheet.paragraph(validity)
    else:
        sheet.lines(
            f"Fecha: {slash_date(deed.granted_on)}",
            f"Escribano: {deed.notary}",
            f"Registro notarial: {deed.notary_registry}",
        )
        sheet.paragraph(
            f"Otorgante: {company.legal_name}, CUIT {formatted_cuit(company.cuit)}, representada por "
            f"{full_name(deed.signed_by)}, DNI {formatted_dni(deed.signed_by)}."
        )
        sheet.paragraph(f"Apoderados: {attorneys}. Actuación: {deed.acting}.")
        sheet.paragraph(f"Facultades: {powers}.")
        sheet.paragraph(validity)
    return Document(f"{company.cuit}-poder", {"document_type": "poder", **label}, sheet.output())


def dni(number: str, variant: int) -> Document:
    p = person(number)
    birth_date = date.fromisoformat(p.birth_date)
    issued_on = date(2019 + int(number) % 5, 1 + int(number) % 12, 10)
    expires_on = issued_on.replace(year=issued_on.year + DNI_VALID_YEARS)
    barcode = DniBarcode(
        procedure_number=f"00{number}4",
        last_name=p.last_name,
        first_name=p.first_name,
        sex="M" if p.cuil.startswith("20") else "F",
        document_number=number,
        copy="AB"[variant],
        birth_date=birth_date,
        issued_on=issued_on,
    )
    label = {
        "document_number": number,
        "last_name": p.last_name,
        "first_name": p.first_name,
        "sex": barcode.sex,
        "copy": barcode.copy,
        "birth_date": birth_date.isoformat(),
        "issued_on": issued_on.isoformat(),
        "expires_on": expires_on.isoformat(),
        "procedure_number": barcode.procedure_number,
    }
    sheet = Sheet("REPÚBLICA ARGENTINA - MERCOSUR\nREGISTRO NACIONAL DE LAS PERSONAS")
    sheet.lines(
        f"Apellido / Surname: {p.last_name}",
        f"Nombre / Name: {p.first_name}",
        f"Sexo / Sex: {barcode.sex}",
        "Nacionalidad / Nationality: ARGENTINA",
        f"Ejemplar: {barcode.copy}",
        f"Fecha de nacimiento / Date of birth: {card_date(birth_date)}",
        f"Fecha de emisión / Date of issue: {card_date(issued_on)}",
        f"Fecha de vencimiento / Date of expiry: {card_date(expires_on)}",
        f"Documento / Document: {formatted_dni(number)}",
        f"Trámite N° {barcode.procedure_number}",
    )
    sheet.barcode(barcode.encode())
    return Document(f"dni-{number}", {"document_type": "dni", **label}, sheet.output())


def unreadable_scan(company: CompanyFile) -> Document:
    label = {"document_type": "estatuto", "legible": False}
    return Document(f"{company.cuit}-estatuto-scan", label, scan(width=180, height=255, rows=30))


def documents() -> Iterator[Document]:
    for variant, company in enumerate(FILES):
        yield constancia(company, variant % 2)
        yield estatuto(company, variant % 2)
        yield acta(company, variant % 2)
        yield registro(company, variant % 2)
        if deed := poder(company, variant % 2):
            yield deed
    people = sorted(
        {o.dni for f in FILES for o in f.officers} | {a for f in FILES if f.poder for a in f.poder.attorneys}
    )
    for variant, number in enumerate(people):
        yield dni(number, variant % 2)
    yield unreadable_scan(FILES[0])
