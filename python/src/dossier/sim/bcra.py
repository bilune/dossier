"""Simulated BCRA Central de Deudores REST API, served from synthetic debtors. Debt amounts are in
thousands of pesos and check amounts in pesos, as the real API reports them."""

from dataclasses import dataclass

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from dossier.sim.control import Control

PERIOD = "202610"
NO_DATA = "No se encontró datos para la identificación ingresada."


@dataclass(frozen=True)
class Debt:
    lender: str
    situation: int
    amount: float
    days_late: int = 0
    judicial: bool = False


@dataclass(frozen=True)
class RejectedCheck:
    cause: str
    lender: int
    number: int
    rejected_on: str
    amount: float
    paid_on: str | None = None


DEBTORS = {
    "30799900013": (
        "PAMPA SUR LOGISTICA S.R.L.",
        (Debt("BANCO DEL PLATA S.A.", 1, 1250.0), Debt("FINANCIERA AUSTRAL S.A.", 1, 310.5)),
    ),
    "30799900021": (
        "RIO CLARO ALIMENTOS S.A.",
        (Debt("BANCO DEL PLATA S.A.", 1, 8800.0), Debt("BANCO COSTERO S.A.", 2, 920.0, 45)),
    ),
    "30799900064": (
        "LITORAL FACTURACION S.A.",
        (Debt("BANCO COSTERO S.A.", 5, 15400.0, 410, judicial=True),),
    ),
    "20900000058": ("SOSA HECTOR DANIEL", (Debt("TARJETAS DEL SUR S.A.", 4, 640.0, 200),)),
    "20900000015": ("PEREYRA JUAN CARLOS", (Debt("BANCO DEL PLATA S.A.", 1, 95.0),)),
}
REJECTED_CHECKS = {
    "30799900064": (
        RejectedCheck("SIN FONDOS", 44, 10293811, "2026-08-04", 1820000.5),
        RejectedCheck("SIN FONDOS", 44, 10293812, "2026-08-04", 2400000.0),
        RejectedCheck("SIN FONDOS", 309, 552001, "2026-09-19", 760000.0),
    ),
    "20900000058": (RejectedCheck("SIN FONDOS", 309, 88123, "2025-03-10", 115000.0, paid_on="2025-04-02"),),
}


def router(control: Control) -> APIRouter:
    api = APIRouter(prefix="/bcra/CentralDeDeudores/v1.0")

    @api.get("/Deudas/{identification}")
    def debts(identification: str) -> Response:
        if failure := control.http_response("bcra"):
            return failure
        if refusal := _refusal(identification, identification in DEBTORS):
            return refusal
        name, owed = DEBTORS[identification]
        entities = [
            {
                "entidad": d.lender,
                "situacion": d.situation,
                "fechaSit1": None,
                "monto": d.amount,
                "diasAtrasoPago": d.days_late,
                "refinanciaciones": False,
                "recategorizacionOblig": False,
                "situacionJuridica": False,
                "irrecDisposicionTecnica": False,
                "enRevision": False,
                "procesoJud": d.judicial,
            }
            for d in owed
        ]
        results = {
            "identificacion": int(identification),
            "denominacion": name,
            "periodos": [{"periodo": PERIOD, "entidades": entities}],
        }
        return JSONResponse({"status": 200, "results": results})

    @api.get("/Deudas/ChequesRechazados/{identification}")
    def rejected_checks(identification: str) -> Response:
        if failure := control.http_response("bcra"):
            return failure
        if refusal := _refusal(identification, identification in REJECTED_CHECKS):
            return refusal
        by_cause: dict[str, dict[int, list[dict[str, object]]]] = {}
        for check in REJECTED_CHECKS[identification]:
            by_cause.setdefault(check.cause, {}).setdefault(check.lender, []).append(
                {
                    "nroCheque": check.number,
                    "fechaRechazo": check.rejected_on,
                    "monto": check.amount,
                    "fechaPago": check.paid_on,
                    "fechaPagoMulta": None,
                    "estadoMulta": None,
                    # True when the query is about a natural person (CUIL prefixes 20, 23, 24, 27).
                    "ctaPersonal": identification[:2] in ("20", "23", "24", "27"),
                    "denomJuridica": None,
                    "enRevision": False,
                    "procesoJud": False,
                }
            )
        causes = [
            {
                "causal": cause,
                "entidades": [{"entidad": lender, "detalle": detail} for lender, detail in lenders.items()],
            }
            for cause, lenders in by_cause.items()
        ]
        name = DEBTORS.get(identification, ("", ()))[0]
        results = {"identificacion": int(identification), "denominacion": name, "causales": causes}
        return JSONResponse({"status": 200, "results": results})

    return api


def _refusal(identification: str, known: bool) -> Response | None:
    if not (identification.isascii() and identification.isdigit() and len(identification) == 11):
        message = "Parámetro erróneo: formato de identificación inválido."
        return JSONResponse({"status": 400, "errorMessages": [message]}, status_code=400)
    if not known:
        return JSONResponse({"status": 404, "errorMessages": [NO_DATA]}, status_code=404)
    return None
