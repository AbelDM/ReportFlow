"""Verificación y descarga de actualizaciones desde GitHub Releases."""

from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests
from packaging.version import InvalidVersion, Version

from utils.version import APP_VERSION, GITHUB_REPO

GITHUB_API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": f"ReportFlow/{APP_VERSION}",
}


@dataclass(slots=True)
class ReleaseInfo:
    """Metadatos de una nueva versión publicada en GitHub Releases."""

    version: str
    tag_name: str
    notes: str
    release_url: str
    installer_url: str | None
    installer_name: str | None


def _parse_version(raw: str) -> Version | None:
    cleaned = (raw or "").strip().lstrip("vV")
    if not cleaned:
        return None
    try:
        return Version(cleaned)
    except InvalidVersion:
        return None


def check_for_updates(
    *,
    repo: str = GITHUB_REPO,
    current_version: str = APP_VERSION,
    timeout: float = 5.0,
    raise_on_error: bool = False,
) -> ReleaseInfo | None:
    """Consulta el último release en GitHub y devuelve ReleaseInfo si es más reciente."""
    if not repo or "TU_USUARIO" in repo:
        return None

    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        response = requests.get(url, headers=GITHUB_API_HEADERS, timeout=timeout)
        if response.status_code == 404:
            # El repositorio aún no tiene releases publicados.
            return None
        response.raise_for_status()
        payload = response.json()
    except Exception:
        if raise_on_error:
            raise
        return None

    tag_name = str(payload.get("tag_name") or "").strip()
    latest_ver = _parse_version(tag_name)
    current_ver = _parse_version(current_version)
    if latest_ver is None or current_ver is None or latest_ver <= current_ver:
        return None

    installer_url: str | None = None
    installer_name: str | None = None
    assets = payload.get("assets") or []
    for asset in assets:
        name = str(asset.get("name") or "")
        download_url = str(asset.get("browser_download_url") or "")
        if not download_url:
            continue
        if name.lower() == "reportflow_setup.exe":
            installer_url = download_url
            installer_name = name
            break
        if name.lower().endswith(".exe") and installer_url is None:
            installer_url = download_url
            installer_name = name

    return ReleaseInfo(
        version=str(latest_ver),
        tag_name=tag_name,
        notes=str(payload.get("body") or "Mejoras generales y correcciones de estabilidad.").strip(),
        release_url=str(payload.get("html_url") or f"https://github.com/{repo}/releases"),
        installer_url=installer_url,
        installer_name=installer_name,
    )


def check_for_updates_async(
    on_result: Callable[[ReleaseInfo | None], None],
    on_error: Callable[[Exception], None] | None = None,
    *,
    timeout: float = 5.0,
    report_errors: bool = False,
) -> threading.Thread:
    """Ejecuta la verificación de actualizaciones en un hilo en segundo plano."""

    def _worker() -> None:
        try:
            info = check_for_updates(timeout=timeout, raise_on_error=report_errors)
            on_result(info)
        except Exception as exc:
            if on_error:
                on_error(exc)
            else:
                on_result(None)

    thread = threading.Thread(target=_worker, name="ReportFlowUpdater", daemon=True)
    thread.start()
    return thread


def download_installer(
    installer_url: str,
    filename: str | None = None,
    *,
    on_progress: Callable[[int, int], None] | None = None,
    timeout: float = 30.0,
) -> Path:
    """Descarga el instalador .exe en una carpeta temporal reportando el progreso."""
    safe_name = filename or "ReportFlow_Setup.exe"
    dest_dir = Path(tempfile.mkdtemp(prefix="reportflow_update_"))
    dest_path = dest_dir / safe_name

    with requests.get(
        installer_url,
        headers=GITHUB_API_HEADERS,
        stream=True,
        timeout=timeout,
    ) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        downloaded = 0
        with open(dest_path, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                fh.write(chunk)
                downloaded += len(chunk)
                if on_progress:
                    on_progress(downloaded, total)

    return dest_path
