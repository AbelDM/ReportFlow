"""Utilidades generales, manejo de rutas, fechas y enlaces para ReportFlow."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import sys
import unicodedata
import webbrowser
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from utils.version import APP_VERSION

APP_NAME = "ReportFlow"
APP_AUTHOR = "Abel Daza"
APP_AUTHOR_PHONE = "+51 994447715"
APP_USER_MODEL_ID = "abeldaza.reportflow.1"

EVIDENCE_PLATFORMS: tuple[str, ...] = (
    "Facebook",
    "Instagram",
    "X (Twitter)",
    "YouTube",
    "LinkedIn",
    "TikTok",
    "Sitio web",
    "Google Drive",
    "Archivo local",
    "Otro",
)

SPANISH_MONTHS: tuple[str, ...] = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)

_URL_SCHEME_RE = re.compile(r"^(https?|ftp|mailto|file)://", re.IGNORECASE)
_WWW_RE = re.compile(r"^www\.", re.IGNORECASE)


def get_base_dir() -> Path:
    """Devuelve el directorio base de recursos compatible con PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def resource_path(relative_path: str | Path) -> Path:
    """Resuelve la ruta absoluta de un recurso empaquetado o en desarrollo."""
    return get_base_dir() / Path(relative_path)


def get_icon_path() -> Path:
    """Devuelve la ruta al archivo .ico de la aplicación."""
    return resource_path(Path("assets") / "app_icon.ico")


def get_logo_png_path() -> Path:
    """Devuelve la ruta al archivo .png del logotipo de la aplicación."""
    return resource_path(Path("assets") / "app_icon.png")


def get_data_dir() -> Path:
    """Devuelve una ruta persistente y segura para almacenar la base de datos.

    En Windows utiliza ``%APPDATA%\\ReportFlow``. Si existe una carpeta ``data``
    junto al ejecutable en modo portable (con un archivo ``portable.flag``),
    utiliza esa carpeta local.
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        portable_dir = exe_dir / "data"
        if (exe_dir / "portable.flag").exists() or (portable_dir / "reportflow.db").exists():
            portable_dir.mkdir(parents=True, exist_ok=True)
            return portable_dir

    appdata = os.environ.get("APPDATA")
    if appdata:
        data_dir = Path(appdata) / APP_NAME
    else:
        data_dir = Path.home() / f".{APP_NAME.lower()}"

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_default_db_path() -> Path:
    """Devuelve la ruta por defecto del archivo SQLite de ReportFlow."""
    return get_data_dir() / "reportflow.db"


def set_windows_app_user_model_id(app_id: str = APP_USER_MODEL_ID) -> None:
    """Configura el AppUserModelID en Windows para mostrar el ícono en la barra de tareas."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def apply_window_icon(window) -> None:
    """Aplica el ícono de ReportFlow a una ventana Tkinter o CustomTkinter."""
    icon_file = get_icon_path()
    if not icon_file.exists():
        return

    icon_str = str(icon_file)

    def _set_icon() -> None:
        try:
            window.iconbitmap(icon_str)
        except Exception:
            pass

    _set_icon()
    # CustomTkinter puede sobrescribir el ícono en CTkToplevel tras ~200 ms en Windows.
    try:
        window.after(220, _set_icon)
    except Exception:
        pass


def today_iso() -> str:
    """Devuelve la fecha actual en formato ISO (YYYY-MM-DD)."""
    return date.today().strftime("%Y-%m-%d")


def today_display() -> str:
    """Devuelve la fecha actual en formato legible (DD/MM/YYYY)."""
    return date.today().strftime("%d/%m/%Y")


def iso_to_display_date(iso_date: str | None) -> str:
    """Convierte YYYY-MM-DD a DD/MM/YYYY."""
    if not iso_date:
        return ""
    cleaned = iso_date.strip()
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return cleaned


def display_to_iso_date(display_date: str) -> str:
    """Convierte DD/MM/YYYY (o YYYY-MM-DD) a YYYY-MM-DD."""
    cleaned = (display_date or "").strip()
    if not cleaned:
        raise ValueError("La fecha no puede estar vacía.")

    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    raise ValueError("Formato de fecha inválido. Use DD/MM/YYYY.")


def is_valid_iso_date(value: str) -> bool:
    """Indica si el texto corresponde a una fecha ISO válida (YYYY-MM-DD)."""
    if not value:
        return False
    try:
        datetime.strptime(value.strip(), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def is_url(value: str | None) -> bool:
    """Detecta si el texto corresponde a una URL web o URI soportada."""
    if not value:
        return False
    cleaned = value.strip()
    if _URL_SCHEME_RE.match(cleaned) or _WWW_RE.match(cleaned):
        return True
    parsed = urlparse(cleaned)
    return bool(parsed.scheme in {"http", "https", "ftp", "file"} and parsed.netloc)


def normalize_evidence_link(value: str | None) -> str:
    """Normaliza espacios y agrega https:// cuando inicia con www."""
    cleaned = (value or "").strip().strip('"').strip("'")
    if not cleaned:
        return ""
    if _WWW_RE.match(cleaned):
        return f"https://{cleaned}"
    return cleaned


def classify_evidence(value: str | None) -> str:
    """Clasifica una evidencia como 'empty', 'url', 'file', 'folder' o 'missing'."""
    cleaned = normalize_evidence_link(value)
    if not cleaned:
        return "empty"
    if is_url(cleaned):
        return "url"
    path = Path(cleaned)
    if path.is_dir():
        return "folder"
    if path.is_file():
        return "file"
    return "missing"


def validate_evidence_link(value: str | None) -> tuple[bool, str]:
    """Valida una URL o ruta local de evidencia.

    Devuelve ``(es_valido, mensaje)``. El campo es opcional, por lo que una cadena
    vacía se considera válida.
    """
    cleaned = normalize_evidence_link(value)
    if not cleaned:
        return True, ""

    if is_url(cleaned):
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() in {"http", "https", "ftp"} and not parsed.netloc:
            return False, "La URL no tiene un dominio válido."
        return True, "URL válida."

    path = Path(cleaned)
    if path.exists():
        return True, "Ruta local encontrada."

    # Acepta rutas con sintaxis válida de Windows/UNC aunque el medio no esté montado.
    if re.match(r"^[a-zA-Z]:[\\/]", cleaned) or cleaned.startswith("\\\\"):
        return True, "Ruta local con formato válido (el archivo no se encuentra actualmente)."

    return False, "Ingrese una URL válida (https://...) o una ruta local existente."


def build_hyperlink_target(value: str | None) -> str:
    """Construye el destino URI adecuado para hipervínculos en Word y Excel."""
    cleaned = normalize_evidence_link(value)
    if not cleaned:
        return ""
    if is_url(cleaned):
        return cleaned
    try:
        return Path(cleaned).resolve().as_uri()
    except Exception:
        normalized = cleaned.replace("\\", "/")
        if not normalized.startswith("/"):
            normalized = "/" + normalized
        return f"file://{normalized}"


def open_evidence(value: str | None) -> tuple[bool, str]:
    """Abre un enlace web o archivo/carpeta local usando el sistema operativo."""
    cleaned = normalize_evidence_link(value)
    if not cleaned:
        return False, "No hay ningún enlace o ruta de evidencia registrada."

    try:
        if is_url(cleaned):
            opened = webbrowser.open(cleaned, new=2)
            if opened:
                return True, "Enlace abierto en el navegador."
            return False, "No se pudo abrir el enlace en el navegador."

        path = Path(cleaned)
        if not path.exists():
            return False, f"No se encontró la ruta local:\n{cleaned}"

        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(path.resolve().as_uri())
        return True, "Archivo o carpeta abierto correctamente."
    except Exception as exc:
        return False, f"No se pudo abrir la evidencia:\n{exc}"


def truncate_text(text: str | None, max_length: int = 58) -> str:
    """Recorta texto largo agregando puntos suspensivos."""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_length:
        return cleaned
    return cleaned[: max_length - 1].rstrip() + "…"


def infer_months_and_year(activities: list[dict]) -> tuple[str, str]:
    """Calcula el mes o meses reportados en español y el año según las actividades."""
    ym_pairs: set[tuple[int, int]] = set()
    for act in activities:
        raw = (act.get("activity_date") or "").strip()
        try:
            dt = datetime.strptime(raw, "%Y-%m-%d")
            ym_pairs.add((dt.year, dt.month))
        except ValueError:
            continue

    if not ym_pairs:
        today = date.today()
        return SPANISH_MONTHS[today.month - 1], str(today.year)

    sorted_pairs = sorted(ym_pairs)
    years = sorted({y for y, _m in sorted_pairs})
    month_nums = []
    for _y, m in sorted_pairs:
        if m not in month_nums:
            month_nums.append(m)

    month_names = [SPANISH_MONTHS[m - 1] for m in month_nums]
    if len(month_names) == 1:
        months_str = month_names[0]
    elif len(month_names) == 2:
        months_str = f"{month_names[0]} y {month_names[1]}"
    else:
        months_str = ", ".join(month_names[:-1]) + f" y {month_names[-1]}"

    year_str = str(years[0]) if len(years) == 1 else f"{years[0]} - {years[-1]}"
    return months_str, year_str


def slugify_text(text: str, max_len: int = 24) -> str:
    """Genera un slug/abreviatura limpia en mayúsculas a partir de un nombre."""
    normalized = unicodedata.normalize("NFKD", (text or "").strip())
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", ascii_only).strip("-").upper()
    return (cleaned[:max_len].rstrip("-")) or "PROY"


def sanitize_filename_part(text: str, max_len: int = 40) -> str:
    """Limpia un fragmento de texto para usarlo de forma segura en nombres de archivo Windows."""
    cleaned = re.sub(r'[\\/:*?"<>|]+', "", (text or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned[:max_len].rstrip("._")


def first_name_and_surname(full_name: str) -> str:
    """Extrae el primer nombre y primer apellido del responsable."""
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "Responsable"
    if len(parts) == 1:
        return parts[0]
    if len(parts) >= 3:
        # Ej. "Abel Alejandro Daza M..." -> primer nombre + tercer token si es compuesto, o 2 primeros.
        return f"{parts[0]}_{parts[1]}"
    return f"{parts[0]}_{parts[1]}"


def build_export_filename(
    *,
    report_title: str,
    project_slug: str,
    responsible_name: str,
    reported_months: str,
    report_year: str,
    extension: str,
    now: datetime | None = None,
) -> str:
    """Construye el nombre de archivo exportado con el formato oficial:
    NombreInforme_SlugProyecto_NombreApellido_Mes_Año_FechaGen_HoraGen.ext
    """
    current = now or datetime.now()
    parts = [
        sanitize_filename_part(report_title or "Informe", 36),
        sanitize_filename_part(project_slug or "GENERAL", 24),
        sanitize_filename_part(first_name_and_surname(responsible_name), 28),
        sanitize_filename_part(reported_months or SPANISH_MONTHS[current.month - 1], 24),
        sanitize_filename_part(report_year or str(current.year), 12),
        current.strftime("%d-%m-%Y"),
        current.strftime("%H-%M"),
    ]
    base = "_".join(p for p in parts if p)
    ext = extension.lstrip(".")
    return f"{base}.{ext}"


def detect_cloud_folders() -> list[tuple[str, Path]]:
    """Detecta carpetas locales sincronizadas comunes de Google Drive, OneDrive o Dropbox."""
    candidates: list[tuple[str, Path]] = []
    home = Path.home()

    possible = [
        ("Google Drive (G:\\Mi unidad)", Path(r"G:\Mi unidad")),
        ("Google Drive (G:\\My Drive)", Path(r"G:\My Drive")),
        ("Google Drive (Usuario)", home / "Google Drive"),
        ("OneDrive", Path(os.environ.get("OneDrive", "")) if os.environ.get("OneDrive") else home / "OneDrive"),
        ("Dropbox", home / "Dropbox"),
    ]
    seen: set[str] = set()
    for label, path in possible:
        try:
            if path and path.exists() and path.is_dir():
                key = str(path.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    candidates.append((label, path))
        except Exception:
            continue
    return candidates


def sync_report_to_cloud(
    source_file: str | Path,
    cloud_root: str | Path,
    *,
    year_folder: str = "",
) -> Path | None:
    """Copia un informe generado dentro de la carpeta sincronizada en la nube."""
    root_str = str(cloud_root or "").strip()
    if not root_str:
        return None
    root = Path(root_str)
    if not root.exists():
        return None

    src = Path(source_file)
    sub = root / "ReportFlow_Informes"
    if year_folder:
        sub = sub / sanitize_filename_part(year_folder, 16)
    sub.mkdir(parents=True, exist_ok=True)
    dest = sub / src.name
    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    return dest


def save_org_logo(source_image: str | Path) -> Path:
    """Copia el logo de la empresa/organización dentro del directorio de datos persistente."""
    src = Path(source_image)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError("La imagen seleccionada no existe.")
    dest = get_data_dir() / f"org_logo{src.suffix.lower() or '.png'}"
    for old in get_data_dir().glob("org_logo.*"):
        if old != dest:
            try:
                old.unlink()
            except Exception:
                pass
    shutil.copy2(src, dest)
    return dest


def save_author_signature(source_image: str | Path) -> Path:
    """Copia la imagen de firma del responsable dentro del directorio de datos persistente."""
    src = Path(source_image)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError("La imagen de firma seleccionada no existe.")
    dest = get_data_dir() / f"author_signature{src.suffix.lower() or '.png'}"
    for old in get_data_dir().glob("author_signature.*"):
        if old != dest:
            try:
                old.unlink()
            except Exception:
                pass
    shutil.copy2(src, dest)
    return dest


def normalize_hex_color(value: str | None, fallback: str = "#1E3A5F") -> str:
    """Valida y normaliza un color hexadecimal en formato #RRGGBB."""
    raw = (value or "").strip()
    if raw and not raw.startswith("#"):
        raw = "#" + raw
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        return raw.upper()
    return fallback.upper()


def play_notification_sound() -> None:
    """Reproduce un sonido de notificación nativo en Windows."""
    if sys.platform == "win32":
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return
        except Exception:
            pass

