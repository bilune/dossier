"""Datasets published on CKAN open-data portals: the latest resource of a package, dated by the
package's `metadata_modified`."""

from datetime import datetime
from urllib.parse import urljoin

import httpx

from dossier.connector_sdk.mirror import Download

DOWNLOAD_TIMEOUT_SECONDS = 120.0


class CkanError(Exception):
    pass


def latest_resource(http: httpx.Client, portal: str, package: str, fmt: str, content_type: str) -> Download:
    """Downloads the package's last resource of format `fmt` (portals list resources oldest first)."""
    response = http.get(f"{portal}/api/3/action/package_show", params={"id": package})
    response.raise_for_status()
    body = response.json()
    if not body.get("success"):
        raise CkanError(f"package_show failed for {package}")
    result = body["result"]
    resources = [r for r in result.get("resources", []) if str(r.get("format", "")).upper() == fmt]
    if not resources:
        raise CkanError(f"{package} has no {fmt} resource")
    resource = resources[-1]
    modified = datetime.fromisoformat(result["metadata_modified"]).date()
    data = http.get(urljoin(f"{portal}/", resource["url"]), timeout=DOWNLOAD_TIMEOUT_SECONDS)
    data.raise_for_status()
    return Download(data.content, f"download:{resource['name']}", content_type, modified)
