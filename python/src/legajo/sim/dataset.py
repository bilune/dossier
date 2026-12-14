"""Synthetic taxpayers served by the simulator. CUIT bodies 30-7999xxxx are reserved for synthetic
companies so they are recognizable and unlikely to match real records."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Taxpayer:
    cuit: str
    legal_name: str
    status: str  # ARCA estadoClave
    person_type: str  # FISICA or JURIDICA


TAXPAYERS = {
    t.cuit: t
    for t in (
        Taxpayer("30799900013", "PAMPA SUR LOGISTICA S.R.L.", "ACTIVO", "JURIDICA"),
        Taxpayer("30799900021", "RIO CLARO ALIMENTOS S.A.", "ACTIVO", "JURIDICA"),
        Taxpayer("30799900048", "TALLERES DEL OESTE S.A.S.", "INACTIVO", "JURIDICA"),
    )
}
