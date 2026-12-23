"""Ventana principal (Dashboard moderno) de ReportFlow."""

from __future__ import annotations

import threading
from datetime import datetime
from tkinter import colorchooser, filedialog, messagebox
from typing import Any

import customtkinter as ctk

from database.db_manager import DatabaseError, DatabaseManager
from ui.activity_modal import ActivityModal
from ui.cloud_account_modal import CloudAccountModal
from ui.info_modals import AuthorModal, UserGuideModal
from ui.settings_modal import QuickFolderDialog, QuickProjectDialog, SettingsModal
from ui.sidebar import Sidebar
from ui.theme import COLORS, DatePickerField, center_window
from ui.update_modal import ReminderPromptModal, UpdateAvailableModal
from utils.cloud_auth_sync import SupabaseCloudClient
from utils.helpers import (
    APP_NAME,
    apply_window_icon,
    build_export_filename,
    infer_months_and_year,
    iso_to_display_date,
    normalize_hex_color,
    open_evidence,
    slugify_text,
    sync_report_to_cloud,
    today_iso,
    truncate_text,
)
from utils.reminders import ReminderTracker
from utils.updater import ReleaseInfo, check_for_updates_async
from utils.version import APP_VERSION


class EvidenceLinksModal(ctk.CTkToplevel):
    """Muestra todas las evidencias de una actividad para abrirlas en 1 clic."""

    def __init__(self, parent: ctk.CTk, title: str, evidences: list[dict[str, str]]) -> None:
        super().__init__(parent)
        self.title(f"Evidencias — {APP_NAME}")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(
            header,
            text=f"🔗  Evidencias ({len(evidences)})",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=16, pady=12)

        ctk.CTkLabel(
            wrapper,
            text=truncate_text(title, 66),
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(10, 6))

        scroll = ctk.CTkScrollableFrame(wrapper, fg_color=COLORS["bg_card"], corner_radius=10, height=190)
        scroll.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        for ev in evidences:
            row = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card_alt"], corner_radius=8)
            row.pack(fill="x", padx=4, pady=3)

            ctk.CTkLabel(
                row,
                text=ev.get("platform") or "Otro",
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLORS["badge_bg"],
                text_color=COLORS["badge_text"],
                corner_radius=6,
                padx=8,
                pady=3,
                width=96,
            ).pack(side="left", padx=8, pady=6)

            ctk.CTkLabel(
                row,
                text=truncate_text(ev.get("url", ""), 42),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text_secondary"],
                anchor="w",
            ).pack(side="left", fill="x", expand=True)

            ctk.CTkButton(
                row,
                text="Abrir",
                width=68,
                height=28,
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLORS["primary"],
                hover_color=COLORS["primary_hover"],
                command=lambda _u=ev["url"]: self._open_one(_u),
            ).pack(side="right", padx=8, pady=6)

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkButton(
            footer,
            text="Abrir todos",
            width=110,
            height=34,
            corner_radius=8,
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=lambda: [self._open_one(e["url"]) for e in evidences],
        ).pack(side="left")

        ctk.CTkButton(
            footer,
            text="Cerrar",
            width=92,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right")

        center_window(self, 520, 340, parent)
        self.grab_set()
        self.focus_force()

    def _open_one(self, url: str) -> None:
        ok, msg = open_evidence(url)
        if not ok:
            messagebox.showwarning("Evidencia", msg, parent=self)


class ExportReportDialog(ctk.CTkToplevel):
    """Diálogo previo a la exportación para confirmar/ajustar los datos del informe."""

    def __init__(
        self,
        parent: ctk.CTk,
        *,
        format_label: str,
        defaults: dict[str, str],
    ) -> None:
        super().__init__(parent)
        self.result: dict[str, str] | None = None

        self.title(f"Datos del informe {format_label} — {APP_NAME}")
        self.resizable(True, True)
        self.minsize(520, 480)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        # 1. Encabezado fijo arriba
        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=58)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(
            header,
            text=f"Confirmar encabezado del informe {format_label}",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=18, pady=15)

        # 2. Botonera fija abajo (siempre visible sin importar el escalado DPI)
        footer_bar = ctk.CTkFrame(
            wrapper,
            fg_color=COLORS["bg_card"],
            corner_radius=0,
            border_width=1,
            border_color=COLORS["border"],
            height=62,
        )
        footer_bar.pack(side="bottom", fill="x")
        footer_bar.pack_propagate(False)

        ctk.CTkButton(
            footer_bar,
            text="Cancelar",
            width=110,
            height=38,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right", padx=(8, 16), pady=12)

        ctk.CTkButton(
            footer_bar,
            text="✓  Confirmar y generar",
            width=195,
            height=38,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._confirm,
        ).pack(side="right", pady=12)

        # 3. Formulario desplazable en el centro
        card = ctk.CTkScrollableFrame(wrapper, fg_color=COLORS["bg_card"], corner_radius=12)
        card.pack(side="top", fill="both", expand=True, padx=16, pady=12)
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        self._entries: dict[str, ctk.CTkEntry] = {}

        def _add_full(row_i: int, label: str, key: str, placeholder: str = "") -> None:
            ctk.CTkLabel(
                card, text=label, font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
            ).grid(row=row_i, column=0, columnspan=2, sticky="ew", padx=14, pady=(10, 3))
            e = ctk.CTkEntry(card, placeholder_text=placeholder, height=34, corner_radius=8)
            e.insert(0, defaults.get(key, ""))
            e.grid(row=row_i + 1, column=0, columnspan=2, sticky="ew", padx=14)
            self._entries[key] = e

        _add_full(0, "Nombre de Informe *", "report_title", "Ej. Informe Mensual de Actividades")
        _add_full(2, "Nombre de proyecto", "project_name", "Proyecto o proyectos cubiertos")

        ctk.CTkLabel(
            card, text="Responsable de informe", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=4, column=0, sticky="ew", padx=(14, 6), pady=(10, 3))
        ctk.CTkLabel(
            card, text="Cargo de responsable", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=4, column=1, sticky="ew", padx=(6, 14), pady=(10, 3))

        e_resp = ctk.CTkEntry(card, height=34, corner_radius=8)
        e_resp.insert(0, defaults.get("author_name", "Abel Daza"))
        e_resp.grid(row=5, column=0, sticky="ew", padx=(14, 6))
        self._entries["author_name"] = e_resp

        e_role = ctk.CTkEntry(
            card, placeholder_text="Ej. Especialista en Comunicaciones", height=34, corner_radius=8
        )
        e_role.insert(0, defaults.get("author_role", ""))
        e_role.grid(row=5, column=1, sticky="ew", padx=(6, 14))
        self._entries["author_role"] = e_role

        ctk.CTkLabel(
            card, text="Mes o meses reportados", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=6, column=0, sticky="ew", padx=(14, 6), pady=(10, 3))
        ctk.CTkLabel(
            card, text="Año", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=6, column=1, sticky="ew", padx=(6, 14), pady=(10, 3))

        e_months = ctk.CTkEntry(card, height=34, corner_radius=8)
        e_months.insert(0, defaults.get("reported_months", ""))
        e_months.grid(row=7, column=0, sticky="ew", padx=(14, 6), pady=(0, 10))
        self._entries["reported_months"] = e_months

        e_year = ctk.CTkEntry(card, height=34, corner_radius=8)
        e_year.insert(0, defaults.get("report_year", ""))
        e_year.grid(row=7, column=1, sticky="ew", padx=(6, 14), pady=(0, 10))
        self._entries["report_year"] = e_year

        opt_row = ctk.CTkFrame(card, fg_color=COLORS["bg_card_alt"], corner_radius=8)
        opt_row.grid(row=8, column=0, columnspan=2, sticky="ew", padx=14, pady=(2, 12))

        self._include_sig_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(
            opt_row,
            text="Incluir firma al final",
            variable=self._include_sig_var,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(side="left", padx=10, pady=8)

        self._selected_color = normalize_hex_color(defaults.get("report_color"), "#1E3A5F")
        self._color_btn = ctk.CTkButton(
            opt_row,
            text=f"Color ({self._selected_color})",
            width=136,
            height=30,
            corner_radius=8,
            fg_color=self._selected_color,
            hover_color=self._selected_color,
            text_color="#FFFFFF",
            command=self._pick_color,
        )
        self._color_btn.pack(side="right", padx=10, pady=8)

        center_window(self, 600, 560, parent)
        self.grab_set()
        self._entries["report_title"].focus_set()

    def _pick_color(self) -> None:
        chosen = colorchooser.askcolor(color=self._selected_color, title="Color de los cuadros", parent=self)
        if chosen and chosen[1]:
            self._selected_color = normalize_hex_color(chosen[1])
            self._color_btn.configure(
                text=f"Color ({self._selected_color})",
                fg_color=self._selected_color,
                hover_color=self._selected_color,
            )

    def _confirm(self) -> None:
        title = self._entries["report_title"].get().strip()
        if not title:
            messagebox.showwarning(
                "Nombre de informe requerido",
                "Ingresa el Nombre de Informe para continuar.",
                parent=self,
            )
            return
        res = {k: e.get().strip() for k, e in self._entries.items()}
        res["report_color"] = self._selected_color
        res["include_signature"] = "1" if self._include_sig_var.get() else "0"
        self.result = res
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
        self.title(f"{APP_NAME} v{APP_VERSION} — Gestión de Actividades e Informes")
        self.minsize(1140, 700)
        self.configure(fg_color=COLORS["bg_app"])
        apply_window_icon(self)

        self._selected_folder_id: int | None = None
        self._selected_project_id: int | None = None
        self._selected_category_id: int | None = None
        self._sort_by: str = "activity_date"
        self._sort_desc: bool = True
        self._search_after_id: str | None = None
        self._suppress_filter_callbacks: bool = False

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
        self.cloud = SupabaseCloudClient()

        self._build_layout(saved_theme)
        self.sidebar.set_cloud_status(self.cloud.user_email if self.cloud.is_authenticated else "")
        center_window(self, 1380, 835)
        self.refresh_all()

        self.after(1500, self._check_updates_silently)
        self.after(2200, lambda: self._auto_sync_cloud_async(refresh_ui=True))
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
            on_edit_folder=self._open_edit_folder,
            on_delete_folder=self._delete_folder_quick,
            on_edit_project=self._open_edit_project,
            on_delete_project=self._delete_project_quick,
            on_manage_categories=lambda: self._open_settings("Categorías"),
            on_open_reminders=lambda: self._open_settings("Recordatorios"),
            on_open_settings=lambda: self._open_settings("General"),
            on_open_guide=self._open_guide,
            on_open_author=self._open_author,
            on_open_cloud_account=self._open_cloud_account,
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
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(16, 10))
        header.grid_columnconfigure(0, weight=1)
        header.grid_columnconfigure(1, weight=0)

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ew", padx=(0, 14))

        badge_row = ctk.CTkFrame(left, fg_color="transparent")
        badge_row.pack(fill="x", pady=(0, 3))

        self.context_badge = ctk.CTkLabel(
            badge_row,
            text="VISTA GLOBAL",
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color=COLORS["sky_soft"],
            text_color=COLORS["sky"],
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.context_badge.pack(side="left")

        self.quick_edit_ctx_btn = ctk.CTkButton(
            badge_row,
            text="Editar",
            width=96,
            height=24,
            corner_radius=6,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._edit_current_context,
        )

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
            text="Registra, filtra y genera informes en Word, PDF y Excel en tiempo real",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.view_subtitle_label.pack(fill="x")

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e")

        ctk.CTkButton(
            actions,
            text="+ Nueva Actividad",
            width=158,
            height=40,
            corner_radius=10,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._open_new_activity,
        ).pack(side="left", padx=(0, 10))

        export_group = ctk.CTkFrame(
            actions,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
            border_width=1,
            border_color=COLORS["border"],
        )
        export_group.pack(side="left")

        ctk.CTkButton(
            export_group,
            text="Word",
            width=76,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._export_word,
        ).pack(side="left", padx=(4, 3), pady=3)

        ctk.CTkButton(
            export_group,
            text="PDF",
            width=68,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"],
            command=self._export_pdf,
        ).pack(side="left", padx=3, pady=3)

        ctk.CTkButton(
            export_group,
            text="Excel",
            width=76,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["success"],
            hover_color=COLORS["success_hover"],
            command=self._export_excel,
        ).pack(side="left", padx=(3, 4), pady=3)

    def _build_filter_bar(self) -> None:
        card = ctk.CTkFrame(
            self.main_area,
            fg_color=COLORS["bg_card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 12))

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
            width=205,
            height=34,
            corner_radius=8,
            command=self._on_category_filter_changed,
        )
        self.category_filter.pack(side="left")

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
            text_color=COLORS["sky"],
        )
        self.filter_status_label.pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            row2,
            text="↺ Limpiar filtros",
            width=126,
            height=32,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._clear_filters,
        ).pack(side="right")

    def _build_kpi_cards(self) -> None:
        kpi_row = ctk.CTkFrame(self.main_area, fg_color="transparent")
        kpi_row.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 12))
        for col in range(3):
            kpi_row.grid_columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_total_val, self.kpi_total_sub = self._create_kpi_card(
            kpi_row,
            col=0,
            badge="ACT",
            title="Actividades filtradas",
            icon_bg=COLORS["badge_bg"],
            icon_fg=COLORS["primary"],
        )
        self.kpi_projects_val, self.kpi_projects_sub = self._create_kpi_card(
            kpi_row,
            col=1,
            badge="PRY",
            title="Proyectos incluidos",
            icon_bg=COLORS["sky_soft"],
            icon_fg=COLORS["sky"],
        )
        self.kpi_top_cat_val, self.kpi_top_cat_sub = self._create_kpi_card(
            kpi_row,
            col=2,
            badge="TOP",
            title="Categoría más frecuente",
            icon_bg=COLORS["amber_soft"],
            icon_fg=COLORS["amber"],
        )

    def _create_kpi_card(
        self,
        parent: ctk.CTkFrame,
        *,
        col: int,
        badge: str,
        title: str,
        icon_bg: tuple[str, str],
        icon_fg: tuple[str, str],
    ) -> tuple[ctk.CTkLabel, ctk.CTkLabel]:
        pad = (0, 10) if col < 2 else (0, 0)
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["bg_card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
            height=88,
        )
        card.grid(row=0, column=col, sticky="ew", padx=pad)
        card.grid_propagate(False)

        icon_box = ctk.CTkFrame(card, width=48, height=48, corner_radius=12, fg_color=icon_bg)
        icon_box.pack(side="left", padx=(14, 12), pady=18)
        icon_box.pack_propagate(False)
        ctk.CTkLabel(
            icon_box,
            text=badge,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=icon_fg,
        ).pack(expand=True)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=12)

        ctk.CTkLabel(
            body,
            text=title.upper(),
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["text_muted"],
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
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        sub_label.pack(fill="x")
        return val_label, sub_label

    def _build_activity_table(self) -> None:
        table_card = ctk.CTkFrame(
            self.main_area,
            fg_color=COLORS["bg_card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        table_card.grid(row=3, column=0, sticky="nsew", padx=22, pady=(0, 18))
        table_card.grid_columnconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=1)

        self._table_columns = [
            ("activity_date", "Fecha", 0, 94),
            ("title", "Título de actividad", 4, 220),
            ("category_name", "Categoría", 2, 155),
            ("project_name", "Proyecto", 2, 140),
            ("indicator", "Indicador", 2, 125),
            (None, "Evidencia", 0, 94),
            (None, "Acciones", 0, 162),
        ]

        header_bar = ctk.CTkFrame(
            table_card,
            fg_color=COLORS["navy"],
            corner_radius=10,
            height=42,
        )
        header_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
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
                btn.grid(row=0, column=idx, sticky="ew", padx=4, pady=5)
                self._header_buttons[sort_key] = btn
            else:
                ctk.CTkLabel(
                    header_bar,
                    text=label,
                    anchor="center" if label == "Acciones" else "w",
                    font=ctk.CTkFont(size=12, weight="bold"),
                    text_color="#FFFFFF",
                ).grid(row=0, column=idx, sticky="ew", padx=8, pady=5)

        self.table_scroll = ctk.CTkScrollableFrame(
            table_card,
            fg_color="transparent",
            corner_radius=0,
        )
        self.table_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 8))
        self.table_scroll.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Recarga de datos y filtros en tiempo real
    # ------------------------------------------------------------------
    def refresh_all(self) -> None:
        self._folders = self.db.list_folders()
        self._projects = self.db.list_projects()
        self._categories = self.db.list_categories()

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
                short_name = (proj.get("slug") or "").strip() or truncate_text(proj["name"], 28)
                self.context_badge.configure(
                    text=f"CARPETA: {truncate_text(proj['folder_name'].upper(), 22)}  ›  PROYECTO"
                )
                self.view_title_label.configure(text=short_name)
                self.view_subtitle_label.configure(text=truncate_text(proj["name"], 68))
                self.quick_edit_ctx_btn.configure(text="Editar proyecto", width=112)
                self.quick_edit_ctx_btn.pack(side="left", padx=(8, 0))
        elif self._selected_folder_id is not None:
            folder = next((f for f in self._folders if int(f["id"]) == self._selected_folder_id), None)
            if folder:
                self.context_badge.configure(text="CARPETA SELECCIONADA")
                self.view_title_label.configure(text=truncate_text(folder["name"], 34))
                self.view_subtitle_label.configure(
                    text=truncate_text(
                        folder.get("description") or "Actividades de todos los proyectos en esta carpeta", 68
                    )
                )
                self.quick_edit_ctx_btn.configure(text="Editar carpeta", width=108)
                self.quick_edit_ctx_btn.pack(side="left", padx=(8, 0))
        else:
            self.context_badge.configure(text="VISTA GLOBAL")
            self.view_title_label.configure(text="Todas las actividades")
            self.view_subtitle_label.configure(
                text="Registra, filtra y genera informes en Word, PDF y Excel en tiempo real"
            )
            self.quick_edit_ctx_btn.pack_forget()

        active_filters = []
        if self.search_var.get().strip():
            active_filters.append("texto")
        if self._selected_category_id is not None:
            active_filters.append("categoría")
        if self.date_from_picker.get_iso_or_empty() or self.date_to_picker.get_iso_or_empty():
            active_filters.append("fechas")

        self.filter_status_label.configure(
            text=f"Filtros activos: {', '.join(active_filters)}" if active_filters else ""
        )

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
            btn.configure(text=labels[key] + (arrow if key == self._sort_by else ""))

    def _update_kpis(self) -> None:
        kpis = self.db.compute_kpis(self._filtered_activities)
        self.kpi_total_val.configure(text=str(kpis["total"]))
        self.kpi_total_sub.configure(
            text="Actividad registrada" if kpis["total"] == 1 else "Registros en la vista actual"
        )

        self.kpi_projects_val.configure(text=str(kpis["project_count"]))
        self.kpi_projects_sub.configure(
            text="Proyecto en el filtro"
            if kpis["project_count"] == 1
            else "Proyectos distintos incluidos"
        )

        top_cat = truncate_text(kpis["top_category"], 26)
        self.kpi_top_cat_val.configure(
            text=top_cat,
            font=ctk.CTkFont(size=15 if len(top_cat) > 15 else 20, weight="bold"),
        )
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
                    "Crea tu primera Carpeta y Proyecto con los botones «+ Carpeta» y «+ Proyecto»\n"
                    "del panel izquierdo, y luego haz clic en «+ Nueva Actividad»."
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
                corner_radius=10,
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

            # 1. Título + observaciones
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
            ctk.CTkLabel(
                row,
                text=truncate_text(act["category_name"], 26),
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["badge_bg"],
                text_color=COLORS["badge_text"],
                corner_radius=6,
                padx=8,
                pady=3,
                anchor="w",
            ).grid(row=0, column=2, sticky="w", padx=6, pady=8)

            # 3. Proyecto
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

            # 5. Evidencia (una o múltiples)
            ev_list = [e for e in (act.get("evidences") or []) if (e.get("url") or "").strip()]
            if not ev_list and (act.get("evidence_link") or "").strip():
                ev_list = [{"platform": "Otro", "url": act["evidence_link"]}]

            if len(ev_list) == 1:
                ctk.CTkButton(
                    row,
                    text="Abrir",
                    width=74,
                    height=28,
                    corner_radius=7,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color=COLORS["sky_soft"],
                    hover_color=COLORS["bg_active"],
                    text_color=COLORS["sky"],
                    command=lambda _link=ev_list[0]["url"]: self._open_evidence_link(_link),
                ).grid(row=0, column=5, sticky="w", padx=6, pady=8)
            elif len(ev_list) > 1:
                ctk.CTkButton(
                    row,
                    text=f"Abrir ({len(ev_list)})",
                    width=84,
                    height=28,
                    corner_radius=7,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color=COLORS["sky_soft"],
                    hover_color=COLORS["bg_active"],
                    text_color=COLORS["sky"],
                    command=lambda _t=act["title"], _evs=ev_list: EvidenceLinksModal(self, _t, _evs),
                ).grid(row=0, column=5, sticky="w", padx=6, pady=8)
            else:
                ctk.CTkLabel(
                    row,
                    text="—",
                    font=ctk.CTkFont(size=12),
                    text_color=COLORS["text_muted"],
                    anchor="w",
                ).grid(row=0, column=5, sticky="ew", padx=12, pady=8)

            # 6. Acciones limpias y bien legibles
            act_box = ctk.CTkFrame(row, fg_color="transparent")
            act_box.grid(row=0, column=6, sticky="e", padx=(4, 8), pady=6)

            ctk.CTkButton(
                act_box,
                text="Editar",
                width=54,
                height=28,
                corner_radius=7,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLORS["bg_hover"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["text_primary"],
                command=lambda _a=act: self._open_edit_activity(_a),
            ).pack(side="left", padx=2)

            ctk.CTkButton(
                act_box,
                text="Copiar",
                width=54,
                height=28,
                corner_radius=7,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLORS["sky_soft"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["sky"],
                command=lambda _a=act: self._open_duplicate_activity(_a),
            ).pack(side="left", padx=2)

            ctk.CTkButton(
                act_box,
                text="✕",
                width=30,
                height=28,
                corner_radius=7,
                font=ctk.CTkFont(size=12, weight="bold"),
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
    # Acciones rápidas sobre carpetas, proyectos, actividades y ayuda
    # ------------------------------------------------------------------
    def _edit_current_context(self) -> None:
        if self._selected_project_id is not None:
            proj = next((p for p in self._projects if int(p["id"]) == self._selected_project_id), None)
            if proj:
                self._open_edit_project(proj)
        elif self._selected_folder_id is not None:
            folder = next((f for f in self._folders if int(f["id"]) == self._selected_folder_id), None)
            if folder:
                self._open_edit_folder(folder)

    def _open_new_folder(self) -> None:
        QuickFolderDialog(self, self.db, on_saved=lambda _: self.refresh_all())

    def _open_edit_folder(self, folder: dict[str, Any]) -> None:
        QuickFolderDialog(self, self.db, folder=folder, on_saved=lambda _: self.refresh_all())

    def _delete_folder_quick(self, folder: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Eliminar carpeta",
            f"¿Eliminar la carpeta «{folder['name']}»?\n\n"
            f"También se eliminarán sus {folder['project_count']} proyecto(s) y "
            f"{folder['activity_count']} actividad(es).",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_folder(int(folder["id"]))
            self.refresh_all()
        except DatabaseError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def _open_new_project(self, folder_id: int | None = None) -> None:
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
            default_folder_id=folder_id if folder_id is not None else self._selected_folder_id,
            on_saved=lambda _: self.refresh_all(),
        )

    def _open_edit_project(self, project: dict[str, Any]) -> None:
        QuickProjectDialog(self, self.db, project=project, on_saved=lambda _: self.refresh_all())

    def _delete_project_quick(self, project: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Eliminar proyecto",
            f"¿Eliminar el proyecto «{project['name']}» y sus {project['activity_count']} actividad(es)?",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_project(int(project["id"]))
            self.refresh_all()
        except DatabaseError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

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

    def _open_guide(self) -> None:
        UserGuideModal(self)

    def _open_author(self) -> None:
        AuthorModal(self)

    def _open_cloud_account(self) -> None:
        CloudAccountModal(
            self,
            self.db,
            self.cloud,
            on_synced=self._on_cloud_account_updated,
        )

    def _on_cloud_account_updated(self) -> None:
        self.sidebar.set_cloud_status(self.cloud.user_email if self.cloud.is_authenticated else "")
        self.refresh_all()

    def _auto_sync_cloud_async(self, *, refresh_ui: bool = False) -> None:
        if not self.cloud.is_authenticated:
            return

        def _worker() -> None:
            try:
                stats = self.cloud.sync_database(self.db)
                if refresh_ui and any(stats.values()):
                    self.after(0, self.refresh_all)
            except Exception:
                pass

        threading.Thread(target=_worker, name="ReportFlowCloudSync", daemon=True).start()

    def _refresh_and_sync(self) -> None:
        self.refresh_all()
        self._auto_sync_cloud_async(refresh_ui=False)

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
            on_saved=self._refresh_and_sync,
        )

    def _open_edit_activity(self, activity: dict[str, Any]) -> None:
        ActivityModal(
            self,
            self.db,
            mode="edit",
            activity=activity,
            on_saved=self._refresh_and_sync,
        )

    def _open_duplicate_activity(self, activity: dict[str, Any]) -> None:
        ActivityModal(
            self,
            self.db,
            mode="duplicate",
            activity=activity,
            on_saved=self._refresh_and_sync,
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
            self._refresh_and_sync()
        except DatabaseError as exc:
            messagebox.showerror("Error al eliminar", str(exc), parent=self)

    def _open_evidence_link(self, link: str) -> None:
        ok, msg = open_evidence(link)
        if not ok:
            messagebox.showwarning("Evidencia", msg, parent=self)

    # ------------------------------------------------------------------
    # Exportación de informes (Word, PDF y Excel)
    # ------------------------------------------------------------------
    def _default_report_fields(self) -> dict[str, str]:
        settings = self.db.get_all_settings()
        months_str, year_str = infer_months_and_year(self._filtered_activities)

        if self._selected_project_id is not None:
            proj = next((p for p in self._projects if int(p["id"]) == self._selected_project_id), None)
            project_name = proj["name"] if proj else "Proyecto"
        else:
            distinct_projects = sorted({a["project_name"] for a in self._filtered_activities})
            if len(distinct_projects) == 1:
                project_name = distinct_projects[0]
            elif len(distinct_projects) <= 3 and distinct_projects:
                project_name = ", ".join(distinct_projects)
            elif self._selected_folder_id is not None:
                folder = next((f for f in self._folders if int(f["id"]) == self._selected_folder_id), None)
                project_name = f"Carpeta {folder['name']} ({len(distinct_projects)} proyectos)" if folder else "Varios proyectos"
            else:
                project_name = f"Todos los proyectos ({len(distinct_projects)})"

        return {
            "report_title": settings.get("default_report_title", "Informe de Actividades"),
            "project_name": project_name,
            "author_name": settings.get("author_name", "Abel Daza").strip() or "Abel Daza",
            "author_role": settings.get("author_role", "").strip(),
            "report_color": normalize_hex_color(settings.get("report_color"), "#1E3A5F"),
            "reported_months": months_str,
            "report_year": year_str,
        }

    def _resolve_project_slug(self, fallback_name: str) -> str:
        if self._selected_project_id is not None:
            proj = next((p for p in self._projects if int(p["id"]) == self._selected_project_id), None)
            if proj and (proj.get("slug") or "").strip():
                return proj["slug"].strip()
        distinct_slugs = {
            (a.get("project_slug") or "").strip()
            for a in self._filtered_activities
            if (a.get("project_slug") or "").strip()
        }
        if len(distinct_slugs) == 1:
            return next(iter(distinct_slugs))
        return slugify_text(fallback_name)

    def _build_export_metadata(self, fields: dict[str, str]) -> dict[str, Any]:
        settings = self.db.get_all_settings()
        now = datetime.now()
        return {
            "report_title": fields.get("report_title", "Informe de Actividades"),
            "project_name": fields.get("project_name", "Todos los proyectos"),
            "project_slug": self._resolve_project_slug(fields.get("project_name", "GENERAL")),
            "author_name": fields.get("author_name", "Abel Daza") or "Abel Daza",
            "author_role": fields.get("author_role", ""),
            "reported_months": fields.get("reported_months", ""),
            "report_date": now.strftime("%d/%m/%Y"),
            "report_year": fields.get("report_year", now.strftime("%Y")),
            "generated_at": now.strftime("%d/%m/%Y %H:%M"),
            "org_name": settings.get("org_name", "").strip(),
            "org_logo_path": settings.get("org_logo_path", "").strip(),
            "author_signature_path": settings.get("author_signature_path", "").strip(),
            "include_signature": fields.get("include_signature", "1") == "1",
            "report_color": normalize_hex_color(
                fields.get("report_color") or settings.get("report_color"), "#1E3A5F"
            ),
            "kpis": self.db.compute_kpis(self._filtered_activities),
        }

    def _after_export_cloud_sync(self, saved_path, meta: dict[str, Any], file_format: str = "pdf") -> str:
        notes: list[str] = []
        if self.cloud.is_authenticated:
            try:
                self.cloud.upload_generated_report(saved_path, meta, file_format)
                notes.append("☁ Informe subido a tu cuenta (visible en ReportFlow Mobile).")
            except Exception:
                pass

        settings = self.db.get_all_settings()
        auto_copy = str(settings.get("cloud_auto_copy", "0")).strip() in {"1", "true", "True"}
        cloud_dir = (settings.get("cloud_sync_dir") or "").strip()
        if auto_copy and cloud_dir:
            try:
                cloud_copy = sync_report_to_cloud(
                    saved_path, cloud_dir, year_folder=meta.get("report_year", "")
                )
                if cloud_copy:
                    notes.append(f"📁 Copia guardada en carpeta nube:\n{cloud_copy}")
            except Exception:
                pass

        return ("\n\n" + "\n".join(notes)) if notes else ""

    def _ask_report_fields(self, format_label: str) -> dict[str, str] | None:
        dlg = ExportReportDialog(
            self,
            format_label=format_label,
            defaults=self._default_report_fields(),
        )
        self.wait_window(dlg)
        return dlg.result

    def _export_word(self) -> None:
        if not self._filtered_activities:
            messagebox.showinfo(
                "Sin actividades para exportar",
                "No hay actividades en la vista filtrada actual para generar el informe.",
                parent=self,
            )
            return

        fields = self._ask_report_fields("Word (.docx)")
        if not fields:
            return

        from exporters.docx_exporter import export_activities_to_docx

        meta = self._build_export_metadata(fields)
        suggested = build_export_filename(
            report_title=meta["report_title"],
            project_slug=meta["project_slug"],
            responsible_name=meta["author_name"],
            reported_months=meta["reported_months"],
            report_year=meta["report_year"],
            extension="docx",
        )
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe Word",
            initialfile=suggested,
            defaultextension=".docx",
            filetypes=[("Documento de Word", "*.docx")],
        )
        if not dest:
            return

        try:
            saved_path = export_activities_to_docx(self._filtered_activities, dest, meta)
        except Exception as exc:
            messagebox.showerror("Error al exportar Word", str(exc), parent=self)
            return

        cloud_note = self._after_export_cloud_sync(saved_path, meta, "docx")
        if messagebox.askyesno(
            "Informe generado",
            f"El informe Word se guardó correctamente en:\n{saved_path}{cloud_note}\n\n"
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

        fields = self._ask_report_fields("PDF (.pdf)")
        if not fields:
            return

        from exporters.pdf_exporter import export_activities_to_pdf

        meta = self._build_export_metadata(fields)
        suggested = build_export_filename(
            report_title=meta["report_title"],
            project_slug=meta["project_slug"],
            responsible_name=meta["author_name"],
            reported_months=meta["reported_months"],
            report_year=meta["report_year"],
            extension="pdf",
        )
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe PDF",
            initialfile=suggested,
            defaultextension=".pdf",
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not dest:
            return

        try:
            saved_path = export_activities_to_pdf(self._filtered_activities, dest, meta)
        except Exception as exc:
            messagebox.showerror("Error al exportar PDF", str(exc), parent=self)
            return

        cloud_note = self._after_export_cloud_sync(saved_path, meta, "pdf")
        if messagebox.askyesno(
            "PDF generado",
            f"El informe PDF se guardó correctamente en:\n{saved_path}{cloud_note}\n\n"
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

        fields = self._ask_report_fields("Excel (.xlsx)")
        if not fields:
            return

        from exporters.xlsx_exporter import export_activities_to_xlsx

        meta = self._build_export_metadata(fields)
        suggested = build_export_filename(
            report_title=meta["report_title"],
            project_slug=meta["project_slug"],
            responsible_name=meta["author_name"],
            reported_months=meta["reported_months"],
            report_year=meta["report_year"],
            extension="xlsx",
        )
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe Excel",
            initialfile=suggested,
            defaultextension=".xlsx",
            filetypes=[("Libro de Excel", "*.xlsx")],
        )
        if not dest:
            return

        try:
            saved_path = export_activities_to_xlsx(self._filtered_activities, dest, meta)
        except Exception as exc:
            messagebox.showerror("Error al exportar Excel", str(exc), parent=self)
            return

        cloud_note = self._after_export_cloud_sync(saved_path, meta, "xlsx")
        if messagebox.askyesno(
            "Excel generado",
            f"El archivo Excel se guardó correctamente en:\n{saved_path}{cloud_note}\n\n"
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
                    "No se pudo conectar con el servidor de actualizaciones.\n"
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
        sound_enabled = str(self.db.get_setting("reminders_sound", "1")).strip() in {"1", "true", "True"}
        self._reminder_modal = ReminderPromptModal(
            self,
            today_count=len(today_activities),
            slot_label=slot_label,
            sound_enabled=sound_enabled,
            on_register_now=self._open_new_activity,
            on_snooze=lambda mins: self._reminder_tracker.snooze(mins),
            on_skip_today=self._reminder_tracker.skip_today,
        )
