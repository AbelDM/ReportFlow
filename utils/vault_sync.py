"""Sincronización segura Desktop ↔ Móvil mediante bóveda cifrada AES-256-GCM (.rfvault).

Protocolo criptográfico compartido entre ReportFlow Desktop (Python) y ReportFlow Mobile (Flutter):
- KDF: PBKDF2-HMAC-SHA256, 200,000 iteraciones, salt aleatorio de 16 bytes -> clave de 32 bytes.
- Cifrado autenticado: AES-256-GCM con nonce aleatorio de 12 bytes y tag de integridad de 16 bytes.
- Cualquier modificación externa del archivo invalida el tag GCM y es rechazada.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from database.db_manager import DatabaseManager

VAULT_MAGIC = "REPORTFLOW_VAULT"
VAULT_FORMAT_VERSION = 1
PBKDF2_ITERATIONS = 200_000
VAULT_FILENAME = "reportflow_sync.rfvault"
SYNC_SETTINGS_KEYS = ("org_name", "author_name", "author_role", "default_report_title")


class VaultSecurityError(Exception):
    """Se lanza cuando la contraseña es incorrecta o el archivo fue manipulado externamente."""


def get_vault_path(cloud_sync_dir: str | Path) -> Path:
    root = Path(str(cloud_sync_dir).strip())
    sync_dir = root / "ReportFlow_Sync"
    sync_dir.mkdir(parents=True, exist_ok=True)
    return sync_dir / VAULT_FILENAME


def _derive_key(password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    if not password or len(password) < 4:
        raise VaultSecurityError("La contraseña o PIN de sincronización debe tener al menos 4 caracteres.")
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)


def encrypt_vault_payload(payload: dict[str, Any], password: str, *, device: str = "Desktop-Windows") -> str:
    """Cifra un diccionario JSON en el formato .rfvault con AES-256-GCM."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(password, salt, PBKDF2_ITERATIONS)

    plaintext = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    aad = f"{VAULT_MAGIC}:{VAULT_FORMAT_VERSION}".encode("utf-8")
    ct_and_tag = AESGCM(key).encrypt(nonce, plaintext, aad)
    ciphertext, tag = ct_and_tag[:-16], ct_and_tag[-16:]

    envelope = {
        "magic": VAULT_MAGIC,
        "format_version": VAULT_FORMAT_VERSION,
        "kdf": "PBKDF2-HMAC-SHA256",
        "iterations": PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "tag": base64.b64encode(tag).decode("ascii"),
        "updated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "device": device,
    }
    return json.dumps(envelope, ensure_ascii=False, indent=2)


def decrypt_vault_payload(raw_text: str, password: str) -> dict[str, Any]:
    """Verifica autenticidad y descifra el contenido .rfvault."""
    try:
        envelope = json.loads(raw_text)
    except Exception as exc:
        raise VaultSecurityError("El archivo de bóveda está dañado o no tiene un formato válido.") from exc

    if envelope.get("magic") != VAULT_MAGIC:
        raise VaultSecurityError("El archivo seleccionado no es una bóveda válida de ReportFlow.")

    try:
        fmt_ver = int(envelope.get("format_version", 1))
        iterations = int(envelope.get("iterations", PBKDF2_ITERATIONS))
        salt = base64.b64decode(envelope["salt"])
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ciphertext"])
        tag = base64.b64decode(envelope["tag"])
    except Exception as exc:
        raise VaultSecurityError("Estructura de cifrado inválida o manipulada.") from exc

    key = _derive_key(password, salt, iterations)
    aad = f"{VAULT_MAGIC}:{fmt_ver}".encode("utf-8")
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext + tag, aad)
    except InvalidTag as exc:
        raise VaultSecurityError(
            "Contraseña/PIN incorrecta o el archivo fue manipulado externamente."
        ) from exc

    try:
        return json.loads(plaintext.decode("utf-8"))
    except Exception as exc:
        raise VaultSecurityError("El contenido descifrado no es JSON válido.") from exc


def build_db_snapshot(db: DatabaseManager) -> dict[str, Any]:
    """Extrae una instantánea portable completa de la base de datos SQLite."""
    folders = db.list_folders()
    projects = db.list_projects()
    categories = db.list_categories()
    activities = db.list_activities(sort_by="activity_date", sort_desc=True)
    all_settings = db.get_all_settings()

    indicators_all: list[dict[str, Any]] = []
    for proj in projects:
        inds = db.list_project_indicators(int(proj["id"]))
        by_id = {int(i["id"]): i for i in inds}
        for ind in inds:
            parent_code = ""
            parent_name = ""
            if ind.get("parent_id") is not None:
                p_ind = by_id.get(int(ind["parent_id"]))
                if p_ind:
                    parent_code = p_ind.get("code", "")
                    parent_name = p_ind.get("name", "")
            indicators_all.append(
                {
                    "folder_name": proj["folder_name"],
                    "project_name": proj["name"],
                    "code": ind.get("code", ""),
                    "name": ind.get("name", ""),
                    "parent_code": parent_code,
                    "parent_name": parent_name,
                }
            )

    return {
        "schema_version": 1,
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "folders": [
            {"name": f["name"], "description": f.get("description", "")} for f in folders
        ],
        "projects": [
            {
                "folder_name": p["folder_name"],
                "name": p["name"],
                "slug": p.get("slug", ""),
                "coordinator": p.get("coordinator", ""),
                "locations": p.get("locations", ""),
                "start_date": p.get("start_date", ""),
                "end_date": p.get("end_date", ""),
                "description": p.get("description", ""),
            }
            for p in projects
        ],
        "project_indicators": indicators_all,
        "categories": [{"name": c["name"]} for c in categories],
        "activities": [
            {
                "folder_name": a["folder_name"],
                "project_name": a["project_name"],
                "category_name": a["category_name"],
                "title": a["title"],
                "activity_date": a["activity_date"],
                "indicator": a.get("indicator", ""),
                "notes": a.get("notes", ""),
                "updated_at": a.get("updated_at", ""),
                "evidences": [
                    {
                        "platform": e.get("platform", "Otro"),
                        "url": e.get("url", ""),
                        "label": e.get("label", ""),
                    }
                    for e in (a.get("evidences") or [])
                    if (e.get("url") or "").strip()
                ],
            }
            for a in activities
        ],
        "settings": {k: all_settings.get(k, "") for k in SYNC_SETTINGS_KEYS},
    }


def merge_snapshot_into_db(db: DatabaseManager, snapshot: dict[str, Any]) -> dict[str, int]:
    """Fusiona un snapshot descifrado en la BD local sin duplicar ni perder registros."""
    stats = {"folders_added": 0, "projects_added": 0, "activities_added": 0, "activities_updated": 0}

    # 1. Categorías
    existing_cats = {c["name"].strip().lower(): int(c["id"]) for c in db.list_categories()}
    for cat in snapshot.get("categories") or []:
        cname = (cat.get("name") or "").strip()
        if cname and cname.lower() not in existing_cats:
            existing_cats[cname.lower()] = db.create_category(cname)

    # 2. Carpetas
    existing_folders = {f["name"].strip().lower(): int(f["id"]) for f in db.list_folders()}
    for folder in snapshot.get("folders") or []:
        fname = (folder.get("name") or "").strip()
        if not fname:
            continue
        if fname.lower() not in existing_folders:
            existing_folders[fname.lower()] = db.create_folder(fname, folder.get("description", ""))
            stats["folders_added"] += 1

    # 3. Proyectos
    existing_projects = {
        (p["folder_name"].strip().lower(), p["name"].strip().lower()): int(p["id"])
        for p in db.list_projects()
    }
    for proj in snapshot.get("projects") or []:
        fname = (proj.get("folder_name") or "").strip()
        pname = (proj.get("name") or "").strip()
        if not fname or not pname:
            continue
        if fname.lower() not in existing_folders:
            existing_folders[fname.lower()] = db.create_folder(fname)
            stats["folders_added"] += 1
        key = (fname.lower(), pname.lower())
        if key not in existing_projects:
            pid = db.create_project(
                existing_folders[fname.lower()],
                pname,
                proj.get("description", ""),
                slug=proj.get("slug", ""),
                coordinator=proj.get("coordinator", ""),
                locations=proj.get("locations", ""),
                start_date=proj.get("start_date", ""),
                end_date=proj.get("end_date", ""),
            )
            existing_projects[key] = pid
            stats["projects_added"] += 1

    # 4. Indicadores y subindicadores por proyecto
    ind_cache: dict[int, dict[tuple[str, str], int]] = {}
    for ind in snapshot.get("project_indicators") or []:
        fname = (ind.get("folder_name") or "").strip().lower()
        pname = (ind.get("project_name") or "").strip().lower()
        pid = existing_projects.get((fname, pname))
        if not pid:
            continue
        if pid not in ind_cache:
            ind_cache[pid] = {
                ((i.get("code") or "").strip().lower(), i["name"].strip().lower()): int(i["id"])
                for i in db.list_project_indicators(pid)
            }
        code = (ind.get("code") or "").strip()
        name = (ind.get("name") or "").strip()
        if not name:
            continue
        ikey = (code.lower(), name.lower())
        if ikey in ind_cache[pid]:
            continue
        parent_id = None
        p_name = (ind.get("parent_name") or "").strip()
        p_code = (ind.get("parent_code") or "").strip()
        if p_name:
            parent_id = ind_cache[pid].get((p_code.lower(), p_name.lower()))
        ind_cache[pid][ikey] = db.create_project_indicator(pid, name, code=code, parent_id=parent_id)

    # 5. Actividades (merge por clave natural (project_id, title_lower, activity_date))
    existing_acts = {
        (int(a["project_id"]), a["title"].strip().lower(), a["activity_date"].strip()): a
        for a in db.list_activities()
    }
    for act in snapshot.get("activities") or []:
        fname = (act.get("folder_name") or "").strip()
        pname = (act.get("project_name") or "").strip()
        cname = (act.get("category_name") or "").strip()
        title = (act.get("title") or "").strip()
        adate = (act.get("activity_date") or "").strip()
        if not (fname and pname and title and adate):
            continue

        if fname.lower() not in existing_folders:
            existing_folders[fname.lower()] = db.create_folder(fname)
        pid = existing_projects.get((fname.lower(), pname.lower()))
        if not pid:
            pid = db.create_project(existing_folders[fname.lower()], pname)
            existing_projects[(fname.lower(), pname.lower())] = pid

        cid = existing_cats.get(cname.lower())
        if not cid:
            cid = db.create_category(cname or "Otro")
            existing_cats[(cname or "Otro").lower()] = cid

        akey = (pid, title.lower(), adate)
        evs = act.get("evidences") or []
        if akey not in existing_acts:
            db.create_activity(
                project_id=pid,
                title=title,
                category_id=cid,
                activity_date=adate,
                evidences=evs,
                indicator=act.get("indicator", ""),
                notes=act.get("notes", ""),
            )
            stats["activities_added"] += 1
        else:
            local_act = existing_acts[akey]
            remote_ts = (act.get("updated_at") or "").strip()
            local_ts = (local_act.get("updated_at") or "").strip()
            if remote_ts and remote_ts > local_ts:
                db.update_activity(
                    int(local_act["id"]),
                    project_id=pid,
                    title=title,
                    category_id=cid,
                    activity_date=adate,
                    evidences=evs,
                    indicator=act.get("indicator", ""),
                    notes=act.get("notes", ""),
                )
                stats["activities_updated"] += 1

    # 6. Ajustes compartidos (solo llena los vacíos en local)
    remote_settings = snapshot.get("settings") or {}
    local_settings = db.get_all_settings()
    to_update = {}
    for k in SYNC_SETTINGS_KEYS:
        if not local_settings.get(k) and remote_settings.get(k):
            to_update[k] = str(remote_settings[k])
    if to_update:
        db.update_settings(to_update)

    return stats


def export_db_to_vault(db: DatabaseManager, cloud_sync_dir: str | Path, password: str) -> Path:
    """Exporta y cifra la base de datos completa hacia la bóveda en la nube."""
    vault_path = get_vault_path(cloud_sync_dir)
    snapshot = build_db_snapshot(db)
    encrypted = encrypt_vault_payload(snapshot, password, device="Desktop-Windows")
    tmp_path = vault_path.with_suffix(".rfvault.tmp")
    tmp_path.write_text(encrypted, encoding="utf-8")
    tmp_path.replace(vault_path)
    return vault_path


def import_vault_to_db(db: DatabaseManager, cloud_sync_dir: str | Path, password: str) -> dict[str, int]:
    """Lee, verifica integridad, descifra y fusiona la bóveda cifrada en la BD local."""
    vault_path = get_vault_path(cloud_sync_dir)
    if not vault_path.exists():
        raise FileNotFoundError(f"Aún no existe una bóveda sincronizada en:\n{vault_path}")
    raw = vault_path.read_text(encoding="utf-8")
    snapshot = decrypt_vault_payload(raw, password)
    return merge_snapshot_into_db(db, snapshot)


def sync_db_with_vault(
    db: DatabaseManager, cloud_sync_dir: str | Path, password: str
) -> tuple[Path, dict[str, int]]:
    """Sincronización bidireccional segura: fusiona cambios del móvil y sube el estado consolidado."""
    vault_path = get_vault_path(cloud_sync_dir)
    stats = {"folders_added": 0, "projects_added": 0, "activities_added": 0, "activities_updated": 0}
    if vault_path.exists():
        raw = vault_path.read_text(encoding="utf-8")
        snapshot = decrypt_vault_payload(raw, password)
        stats = merge_snapshot_into_db(db, snapshot)
    saved_path = export_db_to_vault(db, cloud_sync_dir, password)
    return saved_path, stats
