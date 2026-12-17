"""Simulated national open-data portal: CKAN `package_show` and the dataset downloads."""

from collections.abc import Callable

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from dossier.sim.control import Control
from dossier.sim.registries import IGJ_MODIFIED, RNS_MODIFIED, igj_zip, rns_csv

RNS = "registro-nacional-de-sociedades"
IGJ = "entidades-constituidas-en-la-inspeccion-general-de-justicia-igj"
DATASETS: dict[str, tuple[str, str, str, str, Callable[[], bytes]]] = {
    # package id: (service, metadata_modified, file, format, content)
    RNS: ("rns", RNS_MODIFIED, "registro-nacional-sociedades-2026-bimestre-5.csv", "CSV", rns_csv),
    IGJ: ("igj", IGJ_MODIFIED, "igj-2026-semestre-2.zip", "ZIP", igj_zip),
}
MEDIA = {"CSV": "text/csv", "ZIP": "application/zip"}


def router(control: Control, base_url: str = "") -> APIRouter:
    api = APIRouter()

    @api.get("/datos/api/3/action/package_show")
    def package_show(id: str) -> Response:
        if id not in DATASETS:
            return JSONResponse({"success": False, "error": {"message": "Not found"}}, status_code=404)
        service, modified, file, fmt, _ = DATASETS[id]
        if failure := control.http_response(service):
            return failure
        resource = {"name": file, "format": fmt, "url": f"{base_url}/datos/dataset/{id}/download/{file}"}
        return JSONResponse(
            {"success": True, "result": {"name": id, "metadata_modified": modified, "resources": [resource]}}
        )

    @api.get("/datos/dataset/{package}/download/{file}")
    def download(package: str, file: str) -> Response:
        if package not in DATASETS or DATASETS[package][2] != file:
            return Response(status_code=404)
        service, _, _, fmt, content = DATASETS[package]
        if failure := control.http_response(service):
            return failure
        return Response(content(), media_type=MEDIA[fmt])

    return api
