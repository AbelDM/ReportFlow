"""Ventana principal (Dashboard) de ReportFlow."""

from __future__ import annotations

from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any

import customtkinter as ctk

from database.db_manager import DatabaseError, DatabaseManager
from ui.activity_modal import ActivityModal
from ui.settings_modal import QuickFolderDialog, QuickProjectDialog, SettingsModal
from ui.sidebar import Sidebar
from ui.theme import COLORS, DatePickerField, center_window
from ui.update_modal import ReminderPromptModal, UpdateAvailableModal
from utils.helpers import (
    APP_NAME,
    apply_window_icon,
    iso_to_display_date,
    open_evidence,
    today_iso,
    truncate_text,
)
from utils.reminders import ReminderTracker
from utils.updater import ReleaseInfo, check_for_updates_async
from utils.version import APP_VERSION


class ReportTitleDialog(ctk.CTkToplevel):
    """Diálogo previo a la exportación Word/PDF para confirmar o ajustar el título del informe."""

    def __init__(
        self, parent: ctk.CTk, default_title: str, format_label: str = "Word (.docx)"
    ) -> None:
        super().__init__(parent)
        self.result: str | None = None

        self.title("Título del informe — ReportFlow")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        card = ctk.CTkFrame(self, fg_color=COLORS["bg_card"], corner_radius=12)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            card,
            text=f"Título del informe {format_label}",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 4))

        ctk.CTkLabel(
            card,
            text="Puedes ajustar el título antes de elegir dónde guardar el documento.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 8))

        self.entry = ctk.CTkEntry(card, height=36, corner_radius=8)
        self.entry.insert(0, default_title)
        self.entry.pack(fill="x", padx=14, pady=(0, 16))
        self.entry.bind("<Return>", lambda _e: self._confirm())

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkButton(
            btns,
            text="Cancelar",
            width=96,
            height=34,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btns,
            text="Continuar",
            width=116,
            height=34,
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._confirm,
        ).pack(side="right")

        center_window(self, 470, 200, parent)
        self.grab_set()
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _confirm(self) -> None:
        title = self.entry.get().strip()
        if not title:
            messagebox.showwarning("Título requerido", "Ingresa un título para el informe.", parent=self)
            return
        self.result = title
        self.destroy()


class ReportFlowApp(ctk.CTk):
    """Aplicación principal de escritorio ReportFlow."""

    ALL_FOLDERS_LABEL = "Todas las carpetas"
    ALL_PROJECTS_LABEL = "Todos los proyectos"
    ALL_CATEGORIES_LABEL = "Todas las categorías"

    def __init__(self, db: DatabaseManager | None = None) -> None:
        self.db = db or DatabaseManager()
        saved_theme = self.db.get_setting("theme", "Light")
        ctk.set_appearance_mode("Dark" if saved_theme.lower() == "dark" else "Light")
        ctk.set_default_color_theme("blue")

        super().__init__()
        self.title(f"{APP_NAME} — Gestión de Actividades e Informes")
        self.minsize(1120, 680)
        self.configure(fg_color=COLORS["bg_app"])
        apply_window_icon(self)

        # Estado de filtros y ordenamiento
        self._selected_folder_id: int | None = None
        self._selected_project_id: int | None = None
        self._selected_category_id: int | None = None
        self._sort_by: str = "activity_date"
        self._sort_desc: bool = True
        self._search_after_id: str | None = None
        self._suppress_filter_callbacks: bool = False

        # Cachés de datos para filtros y exportación
        self._folders: list[dict[str, Any]] = []
        self._projects: list[dict[str, Any]] = []
        self._categories: list[dict[str, Any]] = []
        self._filtered_activities: list[dict[str, Any]] = []
        self._folder_name_to_id: dict[str, int] = {}
        self._project_name_to_id: dict[str, int] = {}
        self._category_name_to_id: dict[str, int] = {}
        self._reminder_tracker = ReminderTracker()
        self._reminder_modal: ReminderPromptModal | None = None
        self._update_modal: UpdateAvailableModal | None = None

        self._build_layout(saved_theme)
        center_window(self, 1360, 820)
        self.refresh_all()

        # Comprobación silenciosa de actualizaciones al iniciar y ciclo de recordatorios
        self.after(1500, self._check_updates_silently)
        self.after(30000, self._check_reminders_tick)

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------
    def _build_layout(self, saved_theme: str) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = Sidebar(
            self,
            on_select_all=self._sidebar_select_all,
            on_select_folder=self._sidebar_select_folder,
            on_select_project=self._sidebar_select_project,
            on_new_folder=self._open_new_folder,
            on_new_project=self._open_new_project,
            on_manage_categories=lambda: self._open_settings("Categorías"),
            on_open_settings=lambda: self._open_settings("General"),
            on_toggle_theme=self._apply_theme,
            initial_theme=saved_theme,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")

        self.main_area = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        self.main_area.grid(row=0, column=1, sticky="nsew")
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(3, weight=1)

        self._build_top_header()
        self._build_filter_bar()
        self._build_kpi_cards()
        self._build_activity_table()

    def _build_top_header(self) -> None:
        header = ctk.CTkFrame(self.main_area, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)

        self.view_title_label = ctk.CTkLabel(
            left,
            text="Todas las actividades",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        )
        self.view_title_label.pack(fill="x")

        self.view_subtitle_label = ctk.CTkLabel(
            left,
            text="Registra, filtra y genera informes en Word y Excel en tiempo real",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.view_subtitle_label.pack(fill="x")

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right")

        ctk.CTkButton(
            actions,
            text="+ Nueva Actividad",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._open_new_activity,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="📄 Word (.docx)",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._export_word,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="📕 PDF (.pdf)",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"],
            command=self._export_pdf,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="📊 Excel (.xlsx)",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["success"],
            hover_color=COLORS["success_hover"],
            command=self._export_excel,
        ).pack(side="left")

    def _build_filter_bar(self) -> None:
        card = ctk.CTkFrame(
            self.main_area,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.grid(row=1, column=0, sticky="ew", padx=20, pady=(4, 10))

        # Fila 1: Búsqueda + Carpeta + Proyecto + Categoría
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(10, 6))

        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(
            row1,
            textvariable=self.search_var,
            placeholder_text="🔍  Buscar por título, indicador u observaciones...",
            height=34,
            corner_radius=8,
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_var.trace_add("write", self._on_search_typed)

        self.folder_filter = ctk.CTkOptionMenu(
            row1,
            values=[self.ALL_FOLDERS_LABEL],
            width=185,
            height=34,
            corner_radius=8,
            command=self._on_folder_filter_changed,
        )
        self.folder_filter.pack(side="left", padx=(0, 8))

        self.project_filter = ctk.CTkOptionMenu(
            row1,
            values=[self.ALL_PROJECTS_LABEL],
            width=195,
            height=34,
            corner_radius=8,
            command=self._on_project_filter_changed,
        )
        self.project_filter.pack(side="left", padx=(0, 8))

        self.category_filter = ctk.CTkOptionMenu(
            row1,
            values=[self.ALL_CATEGORIES_LABEL],
            width=210,
            height=34,
            corner_radius=8,
            command=self._on_category_filter_changed,
        )
        self.category_filter.pack(side="left")

        # Fila 2: Rango de fechas (Desde / Hasta) + Limpiar filtros
        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=12, pady=(0, 10))

        ctk.CTkLabel(
            row2,
            text="Desde:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 6))

        self.date_from_picker = DatePickerField(
            row2,
            placeholder="DD/MM/YYYY",
            allow_clear=True,
            width=175,
            on_change=lambda _iso: self._apply_filters(),
        )
        self.date_from_picker.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(
            row2,
            text="Hasta:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 6))

        self.date_to_picker = DatePickerField(
            row2,
            placeholder="DD/MM/YYYY",
            allow_clear=True,
            width=175,
            on_change=lambda _iso: self._apply_filters(),
        )
        self.date_to_picker.pack(side="left", padx=(0, 14))

        self.filter_status_label = ctk.CTkLabel(
            row2,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
        )
        self.filter_status_label.pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            row2,
            text="Limpiar filtros",
            width=120,
            height=32,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._clear_filters,
        ).pack(side="right")

    def _build_kpi_cards(self) -> None:
        kpi_row = ctk.CTkFrame(self.main_area, fg_color="transparent")
        kpi_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        for col in range(3):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_total_val, self.kpi_total_sub = self._create_kpi_card(
            kpi_row, col=0, title="Total de actividades filtradas", accent=COLORS["primary"]
        )
        self.kpi_projects_val, self.kpi_projects_sub = self._create_kpi_card(
            kpi_row, col=1, title="Proyectos incluidos", accent=COLORS["sky"]
        )
        self.kpi_top_cat_val, self.kpi_top_cat_sub = self._create_kpi_card(
            kpi_row, col=2, title="Categoría más frecuente", accent=COLORS["navy"]
        )

    def _create_kpi_card(
        self, parent: ctk.CTkFrame, *, col: int, title: str, accent: tuple[str, str]
    ) -> tuple[ctk.CTkLabel, ctk.CTkLabel]:
        pad = (0, 8) if col < 2 else (0, 0)
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
            height=84,
        )
        card.grid(row=0, column=col, sticky="ew", padx=pad)
        card.grid_propagate(False)

        bar = ctk.CTkFrame(card, width=5, corner_radius=4, fg_color=accent)
        bar.pack(side="left", fill="y", padx=(10, 10), pady=12)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=10)

        ctk.CTkLabel(
            body,
            text=title,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x")

        val_label = ctk.CTkLabel(
            body,
            text="0",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        )
        val_label.pack(fill="x")

        sub_label = ctk.CTkLabel(
            body,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        )
        sub_label.pack(fill="x")
        return val_label, sub_label

    def _build_activity_table(self) -> None:
        table_card = ctk.CTkFrame(
            self.main_area,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
        )
        table_card.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 18))
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=1)

        # Definición de columnas: (clave_orden, etiqueta, peso, ancho_min)
        self._table_columns = [
            ("activity_date", "Fecha", 0, 96),
            ("title", "Título de actividad", 4, 240),
            ("category_name", "Categoría", 2, 165),
            ("project_name", "Proyecto", 2, 155),
            ("indicator", "Indicador", 2, 130),
            (None, "Evidencia", 0, 105),
            (None, "Acciones", 0, 186),
        ]

        header_bar = ctk.CTkFrame(
            table_card,
            fg_color=COLORS["navy"],
            corner_radius=10,
            height=40,
        )
        header_bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        header_bar.grid_propagate(False)

        self._header_buttons: dict[str, ctk.CTkButton] = {}
        for idx, (sort_key, label, weight, min_w) in enumerate(self._table_columns):
            header_bar.grid_columnconfigure(idx, weight=weight, minsize=min_w)
            if sort_key:
                btn = ctk.CTkButton(
                    header_bar,
                    text=label,
                    anchor="w",
                    height=32,
                    corner_radius=6,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    fg_color="transparent",
                    hover_color=COLORS["navy_hover"],
                    text_color="#FFFFFF",
                    command=lambda _k=sort_key: self._toggle_sort(_k),
                )
                btn.grid(row=0, column=idx, sticky="ew", padx=4, pady=4)
                self._header_buttons[sort_key] = btn
            else:
                ctk.CTkLabel(
                    header_bar,
                    text=label,
                    anchor="center" if label == "Acciones" else "w",
                    font=ctk.CTkFont(size=12, weight="bold"),
                    text_color="#FFFFFF",
                ).grid(row=0, column=idx, sticky="ew", padx=8, pady=4)

        self.table_scroll = ctk.CTkScrollableFrame(
            table_card,
            fg_color="transparent",
            corner_radius=0,
        )
        self.table_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=(0, 8))
        self.table_scroll.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Recarga de datos y filtros en tiempo real
    # ------------------------------------------------------------------
    def refresh_all(self) -> None:
        """Recarga carpetas, proyectos, categorías, sidebar, filtros y tabla."""
        self._folders = self.db.list_folders()
        self._projects = self.db.list_projects()
        self._categories = self.db.list_categories()

        # Validar que las selecciones sigan existiendo
        valid_fids = {int(f["id"]) for f in self._folders}
        if self._selected_folder_id not in valid_fids:
            self._selected_folder_id = None

        valid_pids = {int(p["id"]) for p in self._projects}
        if self._selected_project_id not in valid_pids:
            self._selected_project_id = None

        valid_cids = {int(c["id"]) for c in self._categories}
        if self._selected_category_id not in valid_cids:
            self._selected_category_id = None

        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _sync_filter_dropdowns(self) -> None:
        self._suppress_filter_callbacks = True
        try:
            # Carpetas
            self._folder_name_to_id = {f["name"]: int(f["id"]) for f in self._folders}
            folder_values = [self.ALL_FOLDERS_LABEL] + list(self._folder_name_to_id.keys())
            self.folder_filter.configure(values=folder_values)
            active_folder_name = self.ALL_FOLDERS_LABEL
            if self._selected_folder_id is not None:
                for f in self._folders:
                    if int(f["id"]) == self._selected_folder_id:
                        active_folder_name = f["name"]
                        break
            self.folder_filter.set(active_folder_name)

            # Proyectos (dinámicos según carpeta seleccionada)
            visible_projects = [
                p
                for p in self._projects
                if self._selected_folder_id is None or int(p["folder_id"]) == self._selected_folder_id
            ]
            self._project_name_to_id = {}
            proj_values = [self.ALL_PROJECTS_LABEL]
            for p in visible_projects:
                label = (
                    p["name"]
                    if self._selected_folder_id is not None
                    else f"{p['name']} ({p['folder_name']})"
                )
                self._project_name_to_id[label] = int(p["id"])
                proj_values.append(label)

            self.project_filter.configure(values=proj_values)
            active_proj_label = self.ALL_PROJECTS_LABEL
            if self._selected_project_id is not None:
                for lbl, pid in self._project_name_to_id.items():
                    if pid == self._selected_project_id:
                        active_proj_label = lbl
                        break
                else:
                    self._selected_project_id = None
            self.project_filter.set(active_proj_label)

            # Categorías
            self._category_name_to_id = {c["name"]: int(c["id"]) for c in self._categories}
            cat_values = [self.ALL_CATEGORIES_LABEL] + list(self._category_name_to_id.keys())
            self.category_filter.configure(values=cat_values)
            active_cat_name = self.ALL_CATEGORIES_LABEL
            if self._selected_category_id is not None:
                for c in self._categories:
                    if int(c["id"]) == self._selected_category_id:
                        active_cat_name = c["name"]
                        break
            self.category_filter.set(active_cat_name)
        finally:
            self._suppress_filter_callbacks = False

    def _refresh_sidebar(self) -> None:
        projects_by_folder: dict[int, list[dict[str, Any]]] = {}
        for p in self._projects:
            projects_by_folder.setdefault(int(p["folder_id"]), []).append(p)
        total_activities = sum(int(f["activity_count"]) for f in self._folders)
        self.sidebar.refresh_tree(
            folders=self._folders,
            projects_by_folder=projects_by_folder,
            active_folder_id=self._selected_folder_id,
            active_project_id=self._selected_project_id,
            total_activities=total_activities,
        )

    def _apply_filters(self) -> None:
        search = self.search_var.get().strip()
        date_from = self.date_from_picker.get_iso_or_empty() or None
        date_to = self.date_to_picker.get_iso_or_empty() or None

        self._filtered_activities = self.db.list_activities(
            search=search,
            folder_id=self._selected_folder_id,
            project_id=self._selected_project_id,
            category_id=self._selected_category_id,
            date_from=date_from,
            date_to=date_to,
            sort_by=self._sort_by,
            sort_desc=self._sort_desc,
        )

        self._update_context_header()
        self._update_sort_indicators()
        self._update_kpis()
        self._render_table_rows()

    def _update_context_header(self) -> None:
        if self._selected_project_id is not None:
            proj = next((p for p in self._projects if int(p["id"]) == self._selected_project_id), None)
            if proj:
                self.view_title_label.configure(text=f"Proyecto: {proj['name']}")
                self.view_subtitle_label.configure(text=f"Carpeta: {proj['folder_name']}")
        elif self._selected_folder_id is not None:
            folder = next((f for f in self._folders if int(f["id"]) == self._selected_folder_id), None)
            if folder:
                self.view_title_label.configure(text=f"Carpeta: {folder['name']}")
                desc = folder.get("description") or "Actividades de todos los proyectos en esta carpeta"
                self.view_subtitle_label.configure(text=desc)
        else:
            self.view_title_label.configure(text="Todas las actividades")
            self.view_subtitle_label.configure(
                text="Vista global de carpetas y proyectos registrados"
            )

        active_filters = []
        if self.search_var.get().strip():
            active_filters.append("texto")
        if self._selected_category_id is not None:
            active_filters.append("categoría")
        if self.date_from_picker.get_iso_or_empty() or self.date_to_picker.get_iso_or_empty():
            active_filters.append("fechas")

        if active_filters:
            self.filter_status_label.configure(
                text=f"Filtros activos: {', '.join(active_filters)}"
            )
        else:
            self.filter_status_label.configure(text="")

    def _update_sort_indicators(self) -> None:
        arrow = " ▼" if self._sort_desc else " ▲"
        labels = {
            "activity_date": "Fecha",
            "title": "Título de actividad",
            "category_name": "Categoría",
            "project_name": "Proyecto",
            "indicator": "Indicador",
        }
        for key, btn in self._header_buttons.items():
            text = labels[key] + (arrow if key == self._sort_by else "")
            btn.configure(text=text)

    def _update_kpis(self) -> None:
        kpis = self.db.compute_kpis(self._filtered_activities)
        self.kpi_total_val.configure(text=str(kpis["total"]))
        self.kpi_total_sub.configure(
            text="Actividad registrada" if kpis["total"] == 1 else "Actividades en la vista actual"
        )

        self.kpi_projects_val.configure(text=str(kpis["project_count"]))
        self.kpi_projects_sub.configure(
            text="Proyecto activo en el filtro"
            if kpis["project_count"] == 1
            else "Proyectos distintos incluidos"
        )

        top_cat = truncate_text(kpis["top_category"], 28)
        self.kpi_top_cat_val.configure(text=top_cat, font=ctk.CTkFont(size=16 if len(top_cat) > 16 else 20, weight="bold"))
        if kpis["top_category_count"] > 0:
            pct = (kpis["top_category_count"] / kpis["total"] * 100.0) if kpis["total"] else 0.0
            self.kpi_top_cat_sub.configure(
                text=f"{kpis['top_category_count']} registro(s) ({pct:.0f}%)"
            )
        else:
            self.kpi_top_cat_sub.configure(text="Sin registros en la vista")

    def _render_table_rows(self) -> None:
        for child in self.table_scroll.winfo_children():
            child.destroy()

        if not self._filtered_activities:
            empty = ctk.CTkFrame(self.table_scroll, fg_color="transparent")
            empty.pack(fill="both", expand=True, pady=56)

            if not self._folders or not self._projects:
                msg = (
                    "¡Bienvenido a ReportFlow!\n\n"
                    "Para comenzar, crea una Carpeta y un Proyecto desde el panel izquierdo,\n"
                    "y luego registra tu primera actividad."
                )
            else:
                msg = (
                    "No se encontraron actividades para los filtros seleccionados.\n\n"
                    "Prueba limpiando los filtros o haz clic en «+ Nueva Actividad»."
                )

            ctk.CTkLabel(
                empty,
                text=msg,
                font=ctk.CTkFont(size=13),
                text_color=COLORS["text_muted"],
                justify="center",
            ).pack()
            return

        for idx, act in enumerate(self._filtered_activities):
            bg = COLORS["bg_card_alt"] if idx % 2 else COLORS["bg_card"]
            row = ctk.CTkFrame(
                self.table_scroll,
                fg_color=bg,
                corner_radius=8,
                border_width=1,
                border_color=COLORS["border"],
            )
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)

            for col_i, (_, _, weight, min_w) in enumerate(self._table_columns):
                row.grid_columnconfigure(col_i, weight=weight, minsize=min_w)

            # 0. Fecha
            ctk.CTkLabel(
                row,
                text=iso_to_display_date(act["activity_date"]),
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=(10, 6), pady=10)

            # 1. Título + observaciones breves
            title_box = ctk.CTkFrame(row, fg_color="transparent")
            title_box.grid(row=0, column=1, sticky="ew", padx=6, pady=6)
            ctk.CTkLabel(
                title_box,
                text=truncate_text(act["title"], 58),
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).pack(fill="x")
            if act.get("notes"):
                ctk.CTkLabel(
                    title_box,
                    text=truncate_text(act["notes"].replace("\n", " "), 64),
                    font=ctk.CTkFont(size=10),
                    text_color=COLORS["text_muted"],
                    anchor="w",
                ).pack(fill="x")

            # 2. Categoría
            cat_badge = ctk.CTkLabel(
                row,
                text=truncate_text(act["category_name"], 26),
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["badge_bg"],
                text_color=COLORS["badge_text"],
                corner_radius=6,
                padx=8,
                pady=3,
                anchor="w",
            )
            cat_badge.grid(row=0, column=2, sticky="w", padx=6, pady=8)

            # 3. Proyecto (y carpeta)
            proj_box = ctk.CTkFrame(row, fg_color="transparent")
            proj_box.grid(row=0, column=3, sticky="ew", padx=6, pady=6)
            ctk.CTkLabel(
                proj_box,
                text=truncate_text(act["project_name"], 26),
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).pack(fill="x")
            ctk.CTkLabel(
                proj_box,
                text=truncate_text(act["folder_name"], 26),
                font=ctk.CTkFont(size=10),
                text_color=COLORS["text_muted"],
                anchor="w",
            ).pack(fill="x")

            # 4. Indicador
            ctk.CTkLabel(
                row,
                text=truncate_text(act.get("indicator") or "—", 24),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text_secondary"],
                anchor="w",
            ).grid(row=0, column=4, sticky="ew", padx=6, pady=8)

            # 5. Evidencia (clic directo)
            ev_link = (act.get("evidence_link") or "").strip()
            if ev_link:
                ctk.CTkButton(
                    row,
                    text="🔗 Abrir",
                    width=82,
                    height=28,
                    corner_radius=6,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color=COLORS["sky_soft"],
                    hover_color=COLORS["bg_active"],
                    text_color=COLORS["sky"],
                    command=lambda _link=ev_link: self._open_evidence_link(_link),
                ).grid(row=0, column=5, sticky="w", padx=6, pady=8)
            else:
                ctk.CTkLabel(
                    row,
                    text="—",
                    font=ctk.CTkFont(size=12),
                    text_color=COLORS["text_muted"],
                    anchor="w",
                ).grid(row=0, column=5, sticky="ew", padx=12, pady=8)

            # 6. Acciones (Editar, Duplicar, Eliminar)
            act_box = ctk.CTkFrame(row, fg_color="transparent")
            act_box.grid(row=0, column=6, sticky="e", padx=(4, 8), pady=6)

            ctk.CTkButton(
                act_box,
                text="Editar",
                width=54,
                height=28,
                corner_radius=6,
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["bg_hover"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["text_primary"],
                command=lambda _a=act: self._open_edit_activity(_a),
            ).pack(side="left", padx=2)

            ctk.CTkButton(
                act_box,
                text="Duplicar",
                width=62,
                height=28,
                corner_radius=6,
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["bg_hover"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["text_primary"],
                command=lambda _a=act: self._open_duplicate_activity(_a),
            ).pack(side="left", padx=2)

            ctk.CTkButton(
                act_box,
                text="✕",
                width=30,
                height=28,
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["danger"],
                command=lambda _a=act: self._delete_activity(_a),
            ).pack(side="left", padx=2)

    # ------------------------------------------------------------------
    # Eventos de navegación y filtros
    # ------------------------------------------------------------------
    def _sidebar_select_all(self) -> None:
        self._selected_folder_id = None
        self._selected_project_id = None
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _sidebar_select_folder(self, folder_id: int) -> None:
        self._selected_folder_id = folder_id
        self._selected_project_id = None
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _sidebar_select_project(self, folder_id: int, project_id: int) -> None:
        self._selected_folder_id = folder_id
        self._selected_project_id = project_id
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _on_search_typed(self, *_args) -> None:
        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
        self._search_after_id = self.after(180, self._apply_filters)

    def _on_folder_filter_changed(self, selected: str) -> None:
        if self._suppress_filter_callbacks:
            return
        self._selected_folder_id = self._folder_name_to_id.get(selected)
        self._selected_project_id = None
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _on_project_filter_changed(self, selected: str) -> None:
        if self._suppress_filter_callbacks:
            return
        pid = self._project_name_to_id.get(selected)
        self._selected_project_id = pid
        if pid is not None:
            proj = next((p for p in self._projects if int(p["id"]) == pid), None)
            if proj:
                self._selected_folder_id = int(proj["folder_id"])
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _on_category_filter_changed(self, selected: str) -> None:
        if self._suppress_filter_callbacks:
            return
        self._selected_category_id = self._category_name_to_id.get(selected)
        self._apply_filters()

    def _clear_filters(self) -> None:
        self._selected_folder_id = None
        self._selected_project_id = None
        self._selected_category_id = None
        self.search_var.set("")
        self.date_from_picker.set_iso("")
        self.date_to_picker.set_iso("")
        self._sync_filter_dropdowns()
        self._refresh_sidebar()
        self._apply_filters()

    def _toggle_sort(self, column_key: str) -> None:
        if self._sort_by == column_key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_by = column_key
            self._sort_desc = column_key == "activity_date"
        self._apply_filters()

    def _apply_theme(self, theme_mode: str) -> None:
        normalized = "Dark" if theme_mode.lower() == "dark" else "Light"
        ctk.set_appearance_mode(normalized)
        self.db.set_setting("theme", normalized)
        self.sidebar.set_theme_ui(normalized)

    # ------------------------------------------------------------------
    # Acciones sobre entidades
    # ------------------------------------------------------------------
    def _open_new_folder(self) -> None:
        QuickFolderDialog(self, self.db, on_saved=lambda _: self.refresh_all())

    def _open_new_project(self) -> None:
        if not self._folders:
            create_first = messagebox.askyesno(
                "Crea una carpeta primero",
                "Aún no existe ninguna carpeta. ¿Deseas crear una carpeta ahora?",
                parent=self,
            )
            if create_first:
                QuickFolderDialog(
                    self,
                    self.db,
                    on_saved=lambda fid: self._after_first_folder_for_project(fid),
                )
            return
        QuickProjectDialog(
            self,
            self.db,
            default_folder_id=self._selected_folder_id,
            on_saved=lambda _: self.refresh_all(),
        )

    def _after_first_folder_for_project(self, folder_id: int | None) -> None:
        self.refresh_all()
        if folder_id is not None:
            QuickProjectDialog(
                self,
                self.db,
                default_folder_id=folder_id,
                on_saved=lambda _: self.refresh_all(),
            )

    def _open_settings(self, initial_tab: str = "General") -> None:
        SettingsModal(
            self,
            self.db,
            initial_tab=initial_tab,
            on_data_changed=self.refresh_all,
            on_theme_changed=self._apply_theme,
            on_check_updates=self._check_updates_manual,
            on_reminders_changed=self._reminder_tracker.reset_for_new_config,
            on_test_reminder=lambda: self._show_reminder_modal("prueba"),
        )

    def _open_new_activity(self) -> None:
        if not self._projects:
            messagebox.showinfo(
                "Proyecto requerido",
                "Primero crea al menos una Carpeta y un Proyecto desde el panel izquierdo.",
                parent=self,
            )
            return
        ActivityModal(
            self,
            self.db,
            mode="create",
            default_folder_id=self._selected_folder_id,
            default_project_id=self._selected_project_id,
            on_saved=self.refresh_all,
        )

    def _open_edit_activity(self, activity: dict[str, Any]) -> None:
        ActivityModal(
            self,
            self.db,
            mode="edit",
            activity=activity,
            on_saved=self.refresh_all,
        )

    def _open_duplicate_activity(self, activity: dict[str, Any]) -> None:
        ActivityModal(
            self,
            self.db,
            mode="duplicate",
            activity=activity,
            on_saved=self.refresh_all,
        )

    def _delete_activity(self, activity: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Eliminar actividad",
            f"¿Estás seguro de eliminar la actividad:\n«{activity['title']}»?",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_activity(int(activity["id"]))
            self.refresh_all()
        except DatabaseError as exc:
            messagebox.showerror("Error al eliminar", str(exc), parent=self)

    def _open_evidence_link(self, link: str) -> None:
        ok, msg = open_evidence(link)
        if not ok:
            messagebox.showwarning("Evidencia", msg, parent=self)

    # ------------------------------------------------------------------
    # Exportación de informes (Word y Excel)
    # ------------------------------------------------------------------
    def _build_export_metadata(self, report_title: str) -> dict[str, Any]:
        settings = self.db.get_all_settings()
        folder_label = self.folder_filter.get()
        project_label = self.project_filter.get()
        date_from = self.date_from_picker.get_display()
        date_to = self.date_to_picker.get_display()

        if date_from and date_to:
            date_range = f"Del {date_from} al {date_to}"
        elif date_from:
            date_range = f"Desde {date_from}"
        elif date_to:
            date_range = f"Hasta {date_to}"
        else:
            date_range = "Todas las fechas"

        scope_parts = []
        if folder_label != self.ALL_FOLDERS_LABEL:
            scope_parts.append(f"Carpeta: {folder_label}")
        if project_label != self.ALL_PROJECTS_LABEL:
            scope_parts.append(f"Proyecto: {project_label}")
        scope = " · ".join(scope_parts) if scope_parts else "Todas las carpetas y proyectos"

        return {
            "report_title": report_title,
            "org_name": settings.get("org_name", "").strip(),
            "author_name": settings.get("author_name", "Abel Daza").strip() or "Abel Daza",
            "scope": scope,
            "date_range": date_range,
            "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "kpis": self.db.compute_kpis(self._filtered_activities),
        }

    def _export_word(self) -> None:
        if not self._filtered_activities:
            messagebox.showinfo(
                "Sin actividades para exportar",
                "No hay actividades en la vista filtrada actual para generar el informe.",
                parent=self,
            )
            return

        try:
            from exporters.docx_exporter import export_activities_to_docx
        except ImportError:
            messagebox.showinfo(
                "Módulo pendiente",
                "El exportador Word se habilitará en la Fase 3.",
                parent=self,
            )
            return

        default_title = self.db.get_setting("default_report_title", "Informe de Actividades")
        title_dialog = ReportTitleDialog(self, default_title)
        self.wait_window(title_dialog)
        if not title_dialog.result:
            return

        suggested = f"Informe_ReportFlow_{datetime.now().strftime('%Y%m%d_%H%M')}.docx"
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe Word",
            initialfile=suggested,
            defaultextension=".docx",
            filetypes=[("Documento de Word", "*.docx")],
        )
        if not dest:
            return

        metadata = self._build_export_metadata(title_dialog.result)
        try:
            saved_path = export_activities_to_docx(self._filtered_activities, dest, metadata)
        except Exception as exc:
            messagebox.showerror("Error al exportar Word", str(exc), parent=self)
            return

        if messagebox.askyesno(
            "Informe generado",
            f"El informe Word se guardó correctamente en:\n{saved_path}\n\n"
            "¿Deseas abrir el archivo ahora?",
            parent=self,
        ):
            open_evidence(str(saved_path))

    def _export_excel(self) -> None:
        if not self._filtered_activities:
            messagebox.showinfo(
                "Sin actividades para exportar",
                "No hay actividades en la vista filtrada actual para exportar a Excel.",
                parent=self,
            )
            return

        try:
            from exporters.xlsx_exporter import export_activities_to_xlsx
        except ImportError:
            messagebox.showinfo(
                "Módulo pendiente",
                "El exportador Excel se habilitará en la Fase 3.",
                parent=self,
            )
            return

        suggested = f"Actividades_ReportFlow_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe Excel",
            initialfile=suggested,
            defaultextension=".xlsx",
            filetypes=[("Libro de Excel", "*.xlsx")],
        )
        if not dest:
            return

        default_title = self.db.get_setting("default_report_title", "Informe de Actividades")
        metadata = self._build_export_metadata(default_title)
        try:
            saved_path = export_activities_to_xlsx(self._filtered_activities, dest, metadata)
        except Exception as exc:
            messagebox.showerror("Error al exportar Excel", str(exc), parent=self)
            return

        if messagebox.askyesno(
            "Excel generado",
            f"El archivo Excel se guardó correctamente en:\n{saved_path}\n\n"
            "¿Deseas abrir el archivo ahora?",
            parent=self,
        ):
            open_evidence(str(saved_path))

    def _export_pdf(self) -> None:
        if not self._filtered_activities:
            messagebox.showinfo(
                "Sin actividades para exportar",
                "No hay actividades en la vista filtrada actual para generar el PDF.",
                parent=self,
            )
            return

        from exporters.pdf_exporter import export_activities_to_pdf

        default_title = self.db.get_setting("default_report_title", "Informe de Actividades")
        title_dialog = ReportTitleDialog(self, default_title, format_label="PDF (.pdf)")
        self.wait_window(title_dialog)
        if not title_dialog.result:
            return

        suggested = f"Informe_ReportFlow_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe PDF",
            initialfile=suggested,
            defaultextension=".pdf",
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not dest:
            return

        metadata = self._build_export_metadata(title_dialog.result)
        try:
            saved_path = export_activities_to_pdf(self._filtered_activities, dest, metadata)
        except Exception as exc:
            messagebox.showerror("Error al exportar PDF", str(exc), parent=self)
            return

        if messagebox.askyesno(
            "PDF generado",
            f"El informe PDF se guardó correctamente en:\n{saved_path}\n\n"
            "¿Deseas abrir el archivo ahora?",
            parent=self,
        ):
            open_evidence(str(saved_path))

    # ------------------------------------------------------------------
    # Actualizaciones automáticas (GitHub Releases)
    # ------------------------------------------------------------------
    def _check_updates_silently(self) -> None:
        def _on_result(release: ReleaseInfo | None) -> None:
            if release is not None:
                self.after(0, lambda: self._open_update_modal(release, parent=self))

        check_for_updates_async(_on_result, timeout=5.0, report_errors=False)

    def _check_updates_manual(self, parent_window: ctk.CTkToplevel | None = None) -> None:
        target_parent = parent_window if (parent_window and parent_window.winfo_exists()) else self

        def _on_result(release: ReleaseInfo | None) -> None:
            def _ui() -> None:
                owner = target_parent if target_parent.winfo_exists() else self
                if release is not None:
                    self._open_update_modal(release, parent=owner)
                else:
                    messagebox.showinfo(
                        "ReportFlow actualizado",
                        f"Ya tienes la última versión instalada (v{APP_VERSION}).",
                        parent=owner,
                    )

            self.after(0, _ui)

        def _on_error(_exc: Exception) -> None:
            def _ui() -> None:
                owner = target_parent if target_parent.winfo_exists() else self
                messagebox.showwarning(
                    "Sin conexión",
                    "No se pudo conectar con GitHub para verificar actualizaciones.\n"
                    "Comprueba tu conexión a internet e inténtalo de nuevo.",
                    parent=owner,
                )

            self.after(0, _ui)

        check_for_updates_async(_on_result, _on_error, timeout=5.0, report_errors=True)

    def _open_update_modal(
        self, release: ReleaseInfo, parent: ctk.CTk | ctk.CTkToplevel
    ) -> None:
        if self._update_modal is not None and self._update_modal.winfo_exists():
            self._update_modal.focus_force()
            return
        self._update_modal = UpdateAvailableModal(
            parent,
            release,
            on_close_app=self.destroy,
        )

    # ------------------------------------------------------------------
    # Recordatorios diarios programables
    # ------------------------------------------------------------------
    def _check_reminders_tick(self) -> None:
        try:
            settings = self.db.get_all_settings()
            due_slot = self._reminder_tracker.check_due(settings)
            if due_slot:
                self._show_reminder_modal(due_slot)
        finally:
            if self.winfo_exists():
                self.after(30000, self._check_reminders_tick)

    def _show_reminder_modal(self, slot_label: str) -> None:
        if self._reminder_modal is not None and self._reminder_modal.winfo_exists():
            self._reminder_modal.focus_force()
            return

        today = today_iso()
        today_activities = self.db.list_activities(date_from=today, date_to=today)
        self._reminder_modal = ReminderPromptModal(
            self,
            today_count=len(today_activities),
            slot_label=slot_label,
            on_register_now=self._open_new_activity,
            on_snooze=lambda mins: self._reminder_tracker.snooze(mins),
        )
