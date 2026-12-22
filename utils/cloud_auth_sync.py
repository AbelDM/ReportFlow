"""Cliente de autenticación y sincronización por usuario con Supabase (Auth + PostgREST + Storage)."""

from __future__ import annotations

import json
import mimetypes
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from database.db_manager import DatabaseManager
from utils.helpers import get_data_dir, sanitize_filename_part
from utils.vault_sync import build_db_snapshot, merge_snapshot_into_db

SUPABASE_URL = "https://kjnehxnuqqsrlhfrwizn.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "sb_publishable_GnX4z-vgcTNFhrX3GNn_qg_1OgQQT8O"
SESSION_FILENAME = "cloud_session.json"


class CloudAuthError(Exception):
    """Error controlado de autenticación o sincronización en la nube."""


class SupabaseCloudClient:
    """Gestiona cuenta de usuario, sincronización de actividades e informes en Supabase."""

    def __init__(self, session_path: Path | None = None) -> None:
        self.session_path = session_path or (get_data_dir() / SESSION_FILENAME)
        self._session: dict[str, Any] | None = self._load_session()

    # ------------------------------------------------------------------
    # Sesión local
    # ------------------------------------------------------------------
    def _load_session(self) -> dict[str, Any] | None:
        if not self.session_path.exists():
            return None
        try:
            data = json.loads(self.session_path.read_text(encoding="utf-8"))
            if data.get("access_token") and data.get("user_id"):
                return data
        except Exception:
            pass
        return None

    def _save_session(self, session: dict[str, Any] | None) -> None:
        self._session = session
        if session is None:
            try:
                if self.session_path.exists():
                    self.session_path.unlink()
            except Exception:
                pass
            return
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        self.session_path.write_text(json.dumps(session, indent=2), encoding="utf-8")

    @property
    def is_authenticated(self) -> bool:
        return bool(self._session and self._session.get("access_token") and self._session.get("user_id"))

    @property
    def user_email(self) -> str:
        return str((self._session or {}).get("email", ""))

    @property
    def user_id(self) -> str:
        return str((self._session or {}).get("user_id", ""))

    def _base_headers(self, *, auth: bool = True) -> dict[str, str]:
        headers = {
            "apikey": SUPABASE_PUBLISHABLE_KEY,
            "Content-Type": "application/json",
        }
        if auth and self._session and self._session.get("access_token"):
            headers["Authorization"] = f"Bearer {self._session['access_token']}"
        return headers

    @staticmethod
    def _extract_error(resp: requests.Response, fallback: str) -> str:
        try:
            data = resp.json()
            for key in ("msg", "error_description", "message", "error"):
                if data.get(key):
                    return str(data[key])
        except Exception:
            pass
        return f"{fallback} (HTTP {resp.status_code})"

    # ------------------------------------------------------------------
    # Auth (Registro, Login, Refresh, Logout)
    # ------------------------------------------------------------------
    def sign_up(self, email: str, password: str) -> tuple[bool, str]:
        """Crea una cuenta nueva. Devuelve (sesion_iniciada, mensaje)."""
        clean_email = (email or "").strip().lower()
        if not clean_email or "@" not in clean_email:
            raise CloudAuthError("Ingresa un correo electrónico válido.")
        if len(password or "") < 6:
            raise CloudAuthError("La contraseña debe tener al menos 6 caracteres.")

        resp = requests.post(
            f"{SUPABASE_URL}/auth/v1/signup",
            headers=self._base_headers(auth=False),
            json={"email": clean_email, "password": password},
            timeout=15,
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "No se pudo crear la cuenta"))

        data = resp.json()
        access_token = data.get("access_token")
        refresh_token = data.get("refresh_token")
        user = data.get("user") or {}
        if access_token and user.get("id"):
            self._save_session(
                {
                    "user_id": user["id"],
                    "email": user.get("email", clean_email),
                    "access_token": access_token,
                    "refresh_token": refresh_token or "",
                }
            )
            return True, "Cuenta creada y sesión iniciada correctamente."

        return (
            False,
            "Cuenta creada. Revisa tu correo electrónico para confirmar tu cuenta y luego inicia sesión.",
        )

    def sign_in(self, email: str, password: str) -> None:
        clean_email = (email or "").strip().lower()
        if not clean_email or not password:
            raise CloudAuthError("Ingresa tu correo y contraseña.")

        resp = requests.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers=self._base_headers(auth=False),
            json={"email": clean_email, "password": password},
            timeout=15,
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "Correo o contraseña incorrectos"))

        data = resp.json()
        user = data.get("user") or {}
        if not data.get("access_token") or not user.get("id"):
            raise CloudAuthError("Respuesta de autenticación incompleta.")

        self._save_session(
            {
                "user_id": user["id"],
                "email": user.get("email", clean_email),
                "access_token": data["access_token"],
                "refresh_token": data.get("refresh_token", ""),
            }
        )

    def _refresh_if_needed(self) -> bool:
        if not self._session or not self._session.get("refresh_token"):
            return False
        resp = requests.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
            headers=self._base_headers(auth=False),
            json={"refresh_token": self._session["refresh_token"]},
            timeout=15,
        )
        if resp.status_code >= 400:
            return False
        data = resp.json()
        user = data.get("user") or {}
        if data.get("access_token"):
            self._save_session(
                {
                    "user_id": user.get("id") or self._session["user_id"],
                    "email": user.get("email") or self._session.get("email", ""),
                    "access_token": data["access_token"],
                    "refresh_token": data.get("refresh_token") or self._session["refresh_token"],
                }
            )
            return True
        return False

    def _authed_request(self, method: str, url: str, **kwargs) -> requests.Response:
        if not self.is_authenticated:
            raise CloudAuthError("Inicia sesión en tu cuenta de ReportFlow primero.")
        extra_headers = kwargs.pop("headers", {}) or {}
        headers = {**self._base_headers(auth=True), **extra_headers}
        resp = requests.request(method, url, headers=headers, timeout=kwargs.pop("timeout", 20), **kwargs)
        if resp.status_code == 401 and self._refresh_if_needed():
            headers = {**self._base_headers(auth=True), **extra_headers}
            resp = requests.request(method, url, headers=headers, timeout=20, **kwargs)
        return resp

    def sign_out(self) -> None:
        if self.is_authenticated:
            try:
                requests.post(
                    f"{SUPABASE_URL}/auth/v1/logout",
                    headers=self._base_headers(auth=True),
                    timeout=8,
                )
            except Exception:
                pass
        self._save_session(None)

    # ------------------------------------------------------------------
    # Sincronización bidireccional de actividades/proyectos
    # ------------------------------------------------------------------
    def sync_database(self, db: DatabaseManager) -> dict[str, int]:
        """Fusiona cambios de la nube con SQLite local y sube el estado consolidado."""
        stats = {"folders_added": 0, "projects_added": 0, "activities_added": 0, "activities_updated": 0}
        resp = self._authed_request(
            "GET",
            f"{SUPABASE_URL}/rest/v1/user_snapshots",
            params={"user_id": f"eq.{self.user_id}", "select": "payload,updated_at"},
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "Error al consultar la nube"))

        rows = resp.json()
        if rows and isinstance(rows[0].get("payload"), dict) and rows[0]["payload"]:
            stats = merge_snapshot_into_db(db, rows[0]["payload"])

        merged_snapshot = build_db_snapshot(db)
        up_resp = self._authed_request(
            "POST",
            f"{SUPABASE_URL}/rest/v1/user_snapshots",
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            json={
                "user_id": self.user_id,
                "payload": merged_snapshot,
                "device": "Desktop-Windows",
                "updated_at": datetime.utcnow().isoformat() + "Z",
            },
        )
        if up_resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(up_resp, "Error al guardar cambios en la nube"))
        return stats

    # ------------------------------------------------------------------
    # Informes generados (Word, PDF, Excel) en Storage privado + tabla
    # ------------------------------------------------------------------
    def upload_generated_report(
        self,
        file_path: str | Path,
        metadata: dict[str, Any],
        file_format: str,
    ) -> dict[str, Any]:
        """Sube un informe Word/PDF/Excel al bucket privado y lo registra para verlo en el móvil."""
        src = Path(file_path)
        if not src.exists():
            raise CloudAuthError("El archivo de informe no existe.")

        fmt = file_format.lower().lstrip(".")
        safe_name = sanitize_filename_part(src.stem, 80) + f".{fmt}"
        storage_path = f"{self.user_id}/{uuid.uuid4().hex[:10]}_{safe_name}"
        content_type = mimetypes.guess_type(str(src))[0] or "application/octet-stream"

        encoded_path = "/".join(quote(part, safe="") for part in storage_path.split("/"))
        with open(src, "rb") as fh:
            up_resp = self._authed_request(
                "POST",
                f"{SUPABASE_URL}/storage/v1/object/reports/{encoded_path}",
                headers={"Content-Type": content_type, "x-upsert": "true"},
                data=fh.read(),
                timeout=60,
            )
        if up_resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(up_resp, "No se pudo subir el informe a la nube"))

        record = {
            "user_id": self.user_id,
            "report_title": metadata.get("report_title", src.stem),
            "project_name": metadata.get("project_name", ""),
            "file_name": src.name,
            "file_format": fmt,
            "storage_path": storage_path,
            "file_size": src.stat().st_size,
            "reported_months": metadata.get("reported_months", ""),
            "report_year": str(metadata.get("report_year", "")),
        }
        ins_resp = self._authed_request(
            "POST",
            f"{SUPABASE_URL}/rest/v1/generated_reports",
            headers={"Prefer": "return=representation"},
            json=record,
        )
        if ins_resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(ins_resp, "No se pudo registrar el informe"))
        rows = ins_resp.json()
        return rows[0] if rows else record

    def list_cloud_reports(self) -> list[dict[str, Any]]:
        resp = self._authed_request(
            "GET",
            f"{SUPABASE_URL}/rest/v1/generated_reports",
            params={"select": "*", "order": "created_at.desc", "limit": "100"},
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "No se pudo listar los informes"))
        return resp.json()

    def download_cloud_report(self, storage_path: str, dest_path: str | Path) -> Path:
        encoded_path = "/".join(quote(part, safe="") for part in storage_path.split("/"))
        resp = self._authed_request(
            "GET",
            f"{SUPABASE_URL}/storage/v1/object/authenticated/reports/{encoded_path}",
            timeout=60,
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "No se pudo descargar el informe"))
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        return dest

    def delete_cloud_report(self, report_id: str, storage_path: str) -> None:
        encoded_path = "/".join(quote(part, safe="") for part in storage_path.split("/"))
        self._authed_request("DELETE", f"{SUPABASE_URL}/storage/v1/object/reports/{encoded_path}")
        resp = self._authed_request(
            "DELETE",
            f"{SUPABASE_URL}/rest/v1/generated_reports",
            params={"id": f"eq.{report_id}"},
        )
        if resp.status_code >= 400:
            raise CloudAuthError(self._extract_error(resp, "No se pudo eliminar el informe"))
