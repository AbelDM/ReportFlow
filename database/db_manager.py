"""Gestor de base de datos local SQLite3 para ReportFlow."""

from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from utils.helpers import (
    APP_AUTHOR,
    get_default_db_path,
    is_valid_iso_date,
    normalize_evidence_link,
    slugify_text,
)

DEFAULT_CATEGORIES: tuple[str, ...] = (
    "Diseño gráfico",
    "Publicación en redes sociales",
    "Soporte TI",
    "Registro fotográfico",
    "Registro de Filmación",
    "Edición de video",
    "Edición de audio",
    "Creación de materiales audiovisuales",
    "Organización de material audiovisual (selección, archivo, etc.)",
    "Actualización web",
)

DEFAULT_SETTINGS: dict[str, str] = {
    "org_name": "",
    "org_logo_path": "",
    "author_name": APP_AUTHOR,
    "author_role": "",
    "author_signature_path": "",
    "report_color": "#1E3A5F",
    "default_report_title": "Informe de Actividades",
    "theme": "Light",
    "reminders_enabled": "1",
    "reminders_per_day": "2",
    "reminders_start_hour": "09:00",
    "reminders_end_hour": "18:00",
    "reminders_custom_times": "",
    "reminders_sound": "1",
    "cloud_sync_dir": "",
    "cloud_auto_copy": "0",
}

REQUIRED_TABLES: frozenset[str] = frozenset(
    {"folders", "projects", "categories", "activities", "settings"}
)

ALLOWED_SORT_COLUMNS: dict[str, str] = {
    "activity_date": "a.activity_date",
    "title": "LOWER(a.title)",
    "category_name": "LOWER(c.name)",
    "project_name": "LOWER(p.name)",
    "folder_name": "LOWER(f.name)",
    "indicator": "LOWER(a.indicator)",
    "created_at": "a.created_at",
}


class DatabaseError(Exception):
    """Error controlado de negocio o integridad de la base de datos."""


class DatabaseManager:
    """Encapsula el esquema SQLite, migraciones, CRUD completo, filtros y respaldos."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_database()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def initialize_database(self) -> None:
        """Crea tablas, ejecuta migraciones seguras, precarga categorías y ajustes."""
        with self._connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS folders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    folder_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    slug TEXT NOT NULL DEFAULT '',
                    coordinator TEXT NOT NULL DEFAULT '',
                    locations TEXT NOT NULL DEFAULT '',
                    start_date TEXT NOT NULL DEFAULT '',
                    end_date TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE (folder_id, name),
                    FOREIGN KEY (folder_id) REFERENCES folders(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS project_indicators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    parent_id INTEGER NULL,
                    code TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (parent_id) REFERENCES project_indicators(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE
                );

                CREATE TABLE IF NOT EXISTS activities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    category_id INTEGER NOT NULL,
                    activity_date TEXT NOT NULL,
                    evidence_link TEXT NOT NULL DEFAULT '',
                    indicator TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
                );

                CREATE TABLE IF NOT EXISTS activity_evidences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    activity_id INTEGER NOT NULL,
                    platform TEXT NOT NULL DEFAULT 'Otro',
                    url TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (activity_id) REFERENCES activities(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_projects_folder ON projects(folder_id);
                CREATE INDEX IF NOT EXISTS idx_indicators_project ON project_indicators(project_id);
                CREATE INDEX IF NOT EXISTS idx_activities_project ON activities(project_id);
                CREATE INDEX IF NOT EXISTS idx_activities_category ON activities(category_id);
                CREATE INDEX IF NOT EXISTS idx_activities_date ON activities(activity_date);
                CREATE INDEX IF NOT EXISTS idx_evidences_activity ON activity_evidences(activity_id);
                """
            )

            # Migración segura de columnas nuevas en projects para bases existentes
            proj_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(projects)").fetchall()
            }
            for col_name in ("slug", "coordinator", "locations", "start_date", "end_date"):
                if col_name not in proj_cols:
                    conn.execute(
                        f"ALTER TABLE projects ADD COLUMN {col_name} TEXT NOT NULL DEFAULT ''"
                    )

            # Completar slug vacío en proyectos antiguos
            empty_slugs = conn.execute(
                "SELECT id, name FROM projects WHERE slug = '' OR slug IS NULL"
            ).fetchall()
            for row in empty_slugs:
                conn.execute(
                    "UPDATE projects SET slug = ? WHERE id = ?",
                    (slugify_text(row["name"]), row["id"]),
                )

            # Migrar evidence_link antiguo a activity_evidences si aún no tiene filas
            legacy_acts = conn.execute(
                """
                SELECT a.id, a.evidence_link
                FROM activities a
                WHERE a.evidence_link != ''
                  AND NOT EXISTS (
                      SELECT 1 FROM activity_evidences ae WHERE ae.activity_id = a.id
                  )
                """
            ).fetchall()
            for row in legacy_acts:
                conn.execute(
                    "INSERT INTO activity_evidences (activity_id, platform, url, label) VALUES (?, ?, ?, ?)",
                    (row["id"], "Otro", row["evidence_link"], ""),
                )

            existing_categories = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
            if existing_categories == 0:
                conn.executemany(
                    "INSERT INTO categories (name) VALUES (?)",
                    [(cat,) for cat in DEFAULT_CATEGORIES],
                )

            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, value),
                )

    # ------------------------------------------------------------------
    # Folders (Carpetas / Áreas)
    # ------------------------------------------------------------------
    def list_folders(self) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    f.id,
                    f.name,
                    f.description,
                    f.created_at,
                    COUNT(DISTINCT p.id) AS project_count,
                    COUNT(a.id) AS activity_count
                FROM folders f
                LEFT JOIN projects p ON p.folder_id = f.id
                LEFT JOIN activities a ON a.project_id = p.id
                GROUP BY f.id
                ORDER BY LOWER(f.name) ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_folder(self, folder_id: int) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT id, name, description, created_at FROM folders WHERE id = ?",
                (folder_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_folder(self, name: str, description: str = "") -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre de la carpeta es obligatorio.")
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    "INSERT INTO folders (name, description, created_at) VALUES (?, ?, ?)",
                    (clean_name, (description or "").strip(), self._now_iso()),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(f"Ya existe una carpeta llamada '{clean_name}'.") from exc

    def update_folder(self, folder_id: int, name: str, description: str = "") -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre de la carpeta es obligatorio.")
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    "UPDATE folders SET name = ?, description = ? WHERE id = ?",
                    (clean_name, (description or "").strip(), folder_id),
                )
                if cursor.rowcount == 0:
                    raise DatabaseError("La carpeta seleccionada no existe.")
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(f"Ya existe otra carpeta llamada '{clean_name}'.") from exc

    def delete_folder(self, folder_id: int) -> None:
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
            if cursor.rowcount == 0:
                raise DatabaseError("La carpeta seleccionada no existe.")

    # ------------------------------------------------------------------
    # Projects (Proyectos con metadatos completos)
    # ------------------------------------------------------------------
    def list_projects(self, folder_id: int | None = None) -> list[dict[str, Any]]:
        sql = """
            SELECT
                p.id,
                p.folder_id,
                f.name AS folder_name,
                p.name,
                p.slug,
                p.coordinator,
                p.locations,
                p.start_date,
                p.end_date,
                p.description,
                p.created_at,
                COUNT(DISTINCT a.id) AS activity_count,
                (SELECT COUNT(*) FROM project_indicators pi WHERE pi.project_id = p.id) AS indicator_count
            FROM projects p
            INNER JOIN folders f ON f.id = p.folder_id
            LEFT JOIN activities a ON a.project_id = p.id
        """
        params: list[Any] = []
        if folder_id is not None:
            sql += " WHERE p.folder_id = ?"
            params.append(folder_id)
        sql += " GROUP BY p.id ORDER BY LOWER(f.name) ASC, LOWER(p.name) ASC"

        with self._connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                """
                SELECT
                    p.id, p.folder_id, f.name AS folder_name, p.name, p.slug,
                    p.coordinator, p.locations, p.start_date, p.end_date,
                    p.description, p.created_at
                FROM projects p
                INNER JOIN folders f ON f.id = p.folder_id
                WHERE p.id = ?
                """,
                (project_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_project(
        self,
        folder_id: int,
        name: str,
        description: str = "",
        *,
        slug: str = "",
        coordinator: str = "",
        locations: str = "",
        start_date: str = "",
        end_date: str = "",
    ) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre del proyecto es obligatorio.")
        clean_slug = slugify_text(slug) if (slug or "").strip() else slugify_text(clean_name)
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO projects (
                        folder_id, name, slug, coordinator, locations,
                        start_date, end_date, description, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        folder_id,
                        clean_name,
                        clean_slug,
                        (coordinator or "").strip(),
                        (locations or "").strip(),
                        (start_date or "").strip(),
                        (end_date or "").strip(),
                        (description or "").strip(),
                        self._now_iso(),
                    ),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(
                f"Ya existe un proyecto llamado '{clean_name}' en esta carpeta o la carpeta no es válida."
            ) from exc

    def update_project(
        self,
        project_id: int,
        folder_id: int,
        name: str,
        description: str = "",
        *,
        slug: str = "",
        coordinator: str = "",
        locations: str = "",
        start_date: str = "",
        end_date: str = "",
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre del proyecto es obligatorio.")
        clean_slug = slugify_text(slug) if (slug or "").strip() else slugify_text(clean_name)
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    """
                    UPDATE projects
                    SET
                        folder_id = ?,
                        name = ?,
                        slug = ?,
                        coordinator = ?,
                        locations = ?,
                        start_date = ?,
                        end_date = ?,
                        description = ?
                    WHERE id = ?
                    """,
                    (
                        folder_id,
                        clean_name,
                        clean_slug,
                        (coordinator or "").strip(),
                        (locations or "").strip(),
                        (start_date or "").strip(),
                        (end_date or "").strip(),
                        (description or "").strip(),
                        project_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise DatabaseError("El proyecto seleccionado no existe.")
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(
                f"Ya existe otro proyecto llamado '{clean_name}' en la carpeta seleccionada."
            ) from exc

    def delete_project(self, project_id: int) -> None:
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            if cursor.rowcount == 0:
                raise DatabaseError("El proyecto seleccionado no existe.")

    # ------------------------------------------------------------------
    # Project Indicators & Sub-indicators
    # ------------------------------------------------------------------
    def list_project_indicators(self, project_id: int) -> list[dict[str, Any]]:
        """Devuelve indicadores y subindicadores del proyecto ordenados jerárquicamente."""
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT id, project_id, parent_id, code, name, created_at
                FROM project_indicators
                WHERE project_id = ?
                ORDER BY COALESCE(parent_id, id) ASC, parent_id IS NOT NULL ASC, LOWER(code) ASC, id ASC
                """,
                (project_id,),
            ).fetchall()
        items = [dict(r) for r in rows]
        by_id = {int(i["id"]): i for i in items}
        for item in items:
            code = (item.get("code") or "").strip()
            name = (item.get("name") or "").strip()
            base = f"{code} — {name}" if code else name
            if item["parent_id"] is not None:
                parent = by_id.get(int(item["parent_id"]))
                p_code = (parent.get("code") or "").strip() if parent else ""
                item["display_label"] = f"↳ {base}"
                item["full_label"] = f"{p_code} / {base}" if p_code else base
            else:
                item["display_label"] = base
                item["full_label"] = base
        return items

    def create_project_indicator(
        self,
        project_id: int,
        name: str,
        *,
        code: str = "",
        parent_id: int | None = None,
    ) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre del indicador es obligatorio.")
        with self._connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO project_indicators (project_id, parent_id, code, name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (project_id, parent_id, (code or "").strip(), clean_name, self._now_iso()),
            )
            return int(cursor.lastrowid)

    def update_project_indicator(
        self,
        indicator_id: int,
        name: str,
        *,
        code: str = "",
        parent_id: int | None = None,
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre del indicador es obligatorio.")
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE project_indicators
                SET code = ?, name = ?, parent_id = ?
                WHERE id = ?
                """,
                ((code or "").strip(), clean_name, parent_id, indicator_id),
            )
            if cursor.rowcount == 0:
                raise DatabaseError("El indicador seleccionado no existe.")

    def delete_project_indicator(self, indicator_id: int) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM project_indicators WHERE id = ?", (indicator_id,))

    # ------------------------------------------------------------------
    # Categories (Tipos de actividad)
    # ------------------------------------------------------------------
    def list_categories(self) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.id,
                    c.name,
                    COUNT(a.id) AS activity_count
                FROM categories c
                LEFT JOIN activities a ON a.category_id = c.id
                GROUP BY c.id
                ORDER BY LOWER(c.name) ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_category(self, category_id: int) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT id, name FROM categories WHERE id = ?",
                (category_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_category(self, name: str) -> int:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre de la categoría es obligatorio.")
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    "INSERT INTO categories (name) VALUES (?)",
                    (clean_name,),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(f"Ya existe la categoría '{clean_name}'.") from exc

    def update_category(self, category_id: int, name: str) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise DatabaseError("El nombre de la categoría es obligatorio.")
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    "UPDATE categories SET name = ? WHERE id = ?",
                    (clean_name, category_id),
                )
                if cursor.rowcount == 0:
                    raise DatabaseError("La categoría seleccionada no existe.")
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(f"Ya existe otra categoría llamada '{clean_name}'.") from exc

    def delete_category(self, category_id: int) -> None:
        with self._connection() as conn:
            used = conn.execute(
                "SELECT COUNT(*) FROM activities WHERE category_id = ?",
                (category_id,),
            ).fetchone()[0]
            if used > 0:
                raise DatabaseError(
                    f"No se puede eliminar la categoría porque tiene {used} actividad(es) asociada(s)."
                )
            cursor = conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            if cursor.rowcount == 0:
                raise DatabaseError("La categoría seleccionada no existe.")

    # ------------------------------------------------------------------
    # Activities (Registros con múltiples evidencias)
    # ------------------------------------------------------------------
    def _validate_activity_payload(
        self,
        project_id: int,
        title: str,
        category_id: int,
        activity_date: str,
    ) -> tuple[str, str]:
        clean_title = (title or "").strip()
        if not clean_title:
            raise DatabaseError("El título de la actividad es obligatorio.")
        if not project_id:
            raise DatabaseError("Debe seleccionar un proyecto.")
        if not category_id:
            raise DatabaseError("Debe seleccionar una categoría.")
        clean_date = (activity_date or "").strip()
        if not is_valid_iso_date(clean_date):
            raise DatabaseError("La fecha de la actividad debe tener formato válido (YYYY-MM-DD).")
        return clean_title, clean_date

    @staticmethod
    def _normalize_evidences_input(
        evidences: list[dict[str, Any]] | None,
        evidence_link: str = "",
    ) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        if evidences is not None:
            for item in evidences:
                url = normalize_evidence_link(item.get("url", ""))
                if not url:
                    continue
                platform = (item.get("platform") or "Otro").strip() or "Otro"
                label = (item.get("label") or "").strip()
                result.append({"platform": platform, "url": url, "label": label})
        elif (evidence_link or "").strip():
            url = normalize_evidence_link(evidence_link)
            if url:
                result.append({"platform": "Otro", "url": url, "label": ""})
        return result

    def _attach_evidences(
        self, conn: sqlite3.Connection, activities: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not activities:
            return activities
        ids = [int(a["id"]) for a in activities]
        placeholders = ",".join("?" for _ in ids)
        ev_rows = conn.execute(
            f"""
            SELECT id, activity_id, platform, url, label
            FROM activity_evidences
            WHERE activity_id IN ({placeholders})
            ORDER BY id ASC
            """,
            ids,
        ).fetchall()
        grouped: dict[int, list[dict[str, Any]]] = {}
        for r in ev_rows:
            grouped.setdefault(int(r["activity_id"]), []).append(dict(r))

        for act in activities:
            evs = grouped.get(int(act["id"]), [])
            if not evs and (act.get("evidence_link") or "").strip():
                evs = [{"id": 0, "activity_id": act["id"], "platform": "Otro", "url": act["evidence_link"], "label": ""}]
            act["evidences"] = evs
        return activities

    def list_activities(
        self,
        *,
        search: str = "",
        folder_id: int | None = None,
        project_id: int | None = None,
        category_id: int | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        sort_by: str = "activity_date",
        sort_desc: bool = True,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT
                a.id,
                a.project_id,
                p.name AS project_name,
                p.slug AS project_slug,
                p.folder_id,
                f.name AS folder_name,
                a.title,
                a.category_id,
                c.name AS category_name,
                a.activity_date,
                a.evidence_link,
                a.indicator,
                a.notes,
                a.created_at,
                a.updated_at
            FROM activities a
            INNER JOIN projects p ON p.id = a.project_id
            INNER JOIN folders f ON f.id = p.folder_id
            INNER JOIN categories c ON c.id = a.category_id
        """
        conditions: list[str] = []
        params: list[Any] = []

        clean_search = (search or "").strip()
        if clean_search:
            like = f"%{clean_search}%"
            conditions.append(
                "(a.title LIKE ? OR a.indicator LIKE ? OR a.notes LIKE ? OR p.name LIKE ? OR c.name LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        if folder_id is not None:
            conditions.append("p.folder_id = ?")
            params.append(folder_id)

        if project_id is not None:
            conditions.append("a.project_id = ?")
            params.append(project_id)

        if category_id is not None:
            conditions.append("a.category_id = ?")
            params.append(category_id)

        if date_from:
            conditions.append("a.activity_date >= ?")
            params.append(date_from.strip())

        if date_to:
            conditions.append("a.activity_date <= ?")
            params.append(date_to.strip())

        if conditions:
            sql += " WHERE " + " AND ".join(conditions)

        sort_expr = ALLOWED_SORT_COLUMNS.get(sort_by, "a.activity_date")
        direction = "DESC" if sort_desc else "ASC"
        sql += f" ORDER BY {sort_expr} {direction}, a.id DESC"

        with self._connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            activities = [dict(row) for row in rows]
            return self._attach_evidences(conn, activities)

    def get_activity(self, activity_id: int) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                """
                SELECT
                    a.id,
                    a.project_id,
                    p.name AS project_name,
                    p.slug AS project_slug,
                    p.folder_id,
                    f.name AS folder_name,
                    a.title,
                    a.category_id,
                    c.name AS category_name,
                    a.activity_date,
                    a.evidence_link,
                    a.indicator,
                    a.notes,
                    a.created_at,
                    a.updated_at
                FROM activities a
                INNER JOIN projects p ON p.id = a.project_id
                INNER JOIN folders f ON f.id = p.folder_id
                INNER JOIN categories c ON c.id = a.category_id
                WHERE a.id = ?
                """,
                (activity_id,),
            ).fetchone()
            if not row:
                return None
            return self._attach_evidences(conn, [dict(row)])[0]

    def create_activity(
        self,
        *,
        project_id: int,
        title: str,
        category_id: int,
        activity_date: str,
        evidence_link: str = "",
        evidences: list[dict[str, Any]] | None = None,
        indicator: str = "",
        notes: str = "",
    ) -> int:
        clean_title, clean_date = self._validate_activity_payload(
            project_id, title, category_id, activity_date
        )
        ev_list = self._normalize_evidences_input(evidences, evidence_link)
        primary_link = ev_list[0]["url"] if ev_list else ""
        now = self._now_iso()
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO activities (
                        project_id, title, category_id, activity_date,
                        evidence_link, indicator, notes, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        clean_title,
                        category_id,
                        clean_date,
                        primary_link,
                        (indicator or "").strip(),
                        (notes or "").strip(),
                        now,
                        now,
                    ),
                )
                act_id = int(cursor.lastrowid)
                if ev_list:
                    conn.executemany(
                        "INSERT INTO activity_evidences (activity_id, platform, url, label) VALUES (?, ?, ?, ?)",
                        [(act_id, e["platform"], e["url"], e["label"]) for e in ev_list],
                    )
                return act_id
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(
                "El proyecto o la categoría seleccionada no son válidos."
            ) from exc

    def update_activity(
        self,
        activity_id: int,
        *,
        project_id: int,
        title: str,
        category_id: int,
        activity_date: str,
        evidence_link: str = "",
        evidences: list[dict[str, Any]] | None = None,
        indicator: str = "",
        notes: str = "",
    ) -> None:
        clean_title, clean_date = self._validate_activity_payload(
            project_id, title, category_id, activity_date
        )
        ev_list = self._normalize_evidences_input(evidences, evidence_link)
        primary_link = ev_list[0]["url"] if ev_list else ""
        try:
            with self._connection() as conn:
                cursor = conn.execute(
                    """
                    UPDATE activities
                    SET
                        project_id = ?,
                        title = ?,
                        category_id = ?,
                        activity_date = ?,
                        evidence_link = ?,
                        indicator = ?,
                        notes = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        project_id,
                        clean_title,
                        category_id,
                        clean_date,
                        primary_link,
                        (indicator or "").strip(),
                        (notes or "").strip(),
                        self._now_iso(),
                        activity_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise DatabaseError("La actividad seleccionada no existe.")
                conn.execute("DELETE FROM activity_evidences WHERE activity_id = ?", (activity_id,))
                if ev_list:
                    conn.executemany(
                        "INSERT INTO activity_evidences (activity_id, platform, url, label) VALUES (?, ?, ?, ?)",
                        [(activity_id, e["platform"], e["url"], e["label"]) for e in ev_list],
                    )
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(
                "El proyecto o la categoría seleccionada no son válidos."
            ) from exc

    def delete_activity(self, activity_id: int) -> None:
        with self._connection() as conn:
            cursor = conn.execute("DELETE FROM activities WHERE id = ?", (activity_id,))
            if cursor.rowcount == 0:
                raise DatabaseError("La actividad seleccionada no existe.")

    # ------------------------------------------------------------------
    # KPIs y Resúmenes
    # ------------------------------------------------------------------
    @staticmethod
    def compute_kpis(activities: list[dict[str, Any]]) -> dict[str, Any]:
        total = len(activities)
        project_counter = Counter(a["project_name"] for a in activities)
        category_counter = Counter(a["category_name"] for a in activities)

        if category_counter:
            top_category, top_category_count = category_counter.most_common(1)[0]
        else:
            top_category, top_category_count = "—", 0

        by_category = [
            {
                "category": name,
                "count": count,
                "percentage": (count / total * 100.0) if total else 0.0,
            }
            for name, count in category_counter.most_common()
        ]
        by_project = [
            {
                "project": name,
                "count": count,
                "percentage": (count / total * 100.0) if total else 0.0,
            }
            for name, count in project_counter.most_common()
        ]

        return {
            "total": total,
            "project_count": len(project_counter),
            "top_category": top_category,
            "top_category_count": top_category_count,
            "by_category": by_category,
            "by_project": by_project,
        }

    # ------------------------------------------------------------------
    # Settings (Configuración general)
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (key,),
            ).fetchone()
        if row:
            return str(row["value"])
        return DEFAULT_SETTINGS.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    def get_all_settings(self) -> dict[str, str]:
        result = dict(DEFAULT_SETTINGS)
        with self._connection() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            result[str(row["key"])] = str(row["value"])
        return result

    def update_settings(self, updates: dict[str, str]) -> None:
        with self._connection() as conn:
            for key, value in updates.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (key, str(value)),
                )

    # ------------------------------------------------------------------
    # Respaldo y Restauración
    # ------------------------------------------------------------------
    def backup_database(self, destination_path: str | Path) -> Path:
        dest = Path(destination_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src_conn = sqlite3.connect(str(self.db_path))
        dst_conn = sqlite3.connect(str(dest))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
        return dest

    def restore_database(self, source_path: str | Path) -> None:
        src = Path(source_path)
        if not src.exists() or not src.is_file():
            raise DatabaseError("El archivo de respaldo seleccionado no existe.")

        try:
            check_conn = sqlite3.connect(str(src))
            try:
                tables = {
                    row[0]
                    for row in check_conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
            finally:
                check_conn.close()
        except sqlite3.DatabaseError as exc:
            raise DatabaseError("El archivo seleccionado no es una base de datos SQLite válida.") from exc

        if not REQUIRED_TABLES.issubset(tables):
            missing = ", ".join(sorted(REQUIRED_TABLES - tables))
            raise DatabaseError(
                f"El archivo de respaldo no corresponde a ReportFlow (faltan tablas: {missing})."
            )

        if self.db_path.exists():
            safety_backup = self.db_path.with_suffix(".pre_restore.bak")
            self.backup_database(safety_backup)

        src_conn = sqlite3.connect(str(src))
        dst_conn = sqlite3.connect(str(self.db_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        self.initialize_database()
