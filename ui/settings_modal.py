"""Modales de configuración, carpetas, proyectos (con indicadores), categorías, nube y respaldo."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox
from typing import Any, Callable

import customtkinter as ctk
from PIL import Image

from database.db_manager import DatabaseError, DatabaseManager
from ui.theme import COLORS, DatePickerField, center_window
from utils.helpers import (
    apply_window_icon,
    detect_cloud_folders,
    normalize_hex_color,
    open_evidence,
    save_author_signature,
    save_org_logo,
    slugify_text,
)
from utils.reminders import compute_daily_schedule
from utils.vault_sync import (
    VaultSecurityError,
    export_db_to_vault,
    get_vault_path,
    import_vault_to_db,
    sync_db_with_vault,
)
from utils.version import APP_VERSION


class QuickFolderDialog(ctk.CTkToplevel):
    """Diálogo rápido para crear o editar una carpeta."""

    def __init__(
        self,
        parent: ctk.CTk | ctk.CTkToplevel,
        db: DatabaseManager,
        *,
        folder: dict[str, Any] | None = None,
        on_saved: Callable[[int | None], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.folder = folder
        self.on_saved = on_saved

        self.title(("Editar Carpeta" if folder else "Nueva Carpeta") + " — ReportFlow")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        container = ctk.CTkFrame(self, fg_color=COLORS["bg_card"], corner_radius=12)
        container.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            container,
            text="Nombre de la carpeta *",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 4))

        self.name_entry = ctk.CTkEntry(
            container,
            placeholder_text="Ej. 2026 - Comunicaciones",
            height=36,
            corner_radius=8,
        )
        self.name_entry.pack(fill="x", padx=14, pady=(0, 10))

        ctk.CTkLabel(
            container,
            text="Descripción (opcional)",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(2, 4))

        self.desc_entry = ctk.CTkEntry(
            container,
            placeholder_text="Área, año o propósito de la carpeta",
            height=36,
            corner_radius=8,
        )
        self.desc_entry.pack(fill="x", padx=14, pady=(0, 16))

        if folder:
            self.name_entry.insert(0, folder.get("name", ""))
            self.desc_entry.insert(0, folder.get("description", ""))

        btns = ctk.CTkFrame(container, fg_color="transparent")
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
            text="Guardar",
            width=110,
            height=34,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save,
        ).pack(side="right")

        center_window(self, 440, 245, parent)
        self.grab_set()
        self.name_entry.focus_set()

    def _save(self) -> None:
        name = self.name_entry.get().strip()
        desc = self.desc_entry.get().strip()
        try:
            if self.folder:
                self.db.update_folder(int(self.folder["id"]), name, desc)
                saved_id = int(self.folder["id"])
            else:
                saved_id = self.db.create_folder(name, desc)
        except DatabaseError as exc:
            messagebox.showwarning("Validación", str(exc), parent=self)
            return

        if self.on_saved:
            self.on_saved(saved_id)
        self.destroy()


class QuickProjectDialog(ctk.CTkToplevel):
    """Diálogo completo para crear o editar un proyecto con sus detalles e indicadores/subindicadores."""

    def __init__(
        self,
        parent: ctk.CTk | ctk.CTkToplevel,
        db: DatabaseManager,
        *,
        project: dict[str, Any] | None = None,
        default_folder_id: int | None = None,
        on_saved: Callable[[int | None], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.project = self.db.get_project(int(project["id"])) if project else None
        self.on_saved = on_saved

        self._folders = self.db.list_folders()
        self._folder_map = {f["name"]: int(f["id"]) for f in self._folders}
        self._slug_touched = bool(self.project and self.project.get("slug"))
        # Indicadores pendientes cuando el proyecto es nuevo (aún sin ID en BD)
        self._pending_indicators: list[dict[str, Any]] = []
        self._parent_map: dict[str, int | str | None] = {}

        self.title(("Editar Proyecto" if self.project else "Nuevo Proyecto") + " — ReportFlow")
        self.resizable(True, True)
        self.minsize(640, 560)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        self.tabs = ctk.CTkTabview(wrapper, corner_radius=12)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(10, 8))
        self.tab_info = self.tabs.add("Datos del proyecto")
        self.tab_ind = self.tabs.add("Indicadores y Subindicadores")

        self._build_info_tab(default_folder_id)
        self._build_indicators_tab()

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkButton(
            footer,
            text="Cancelar",
            width=104,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            footer,
            text="Guardar proyecto",
            width=155,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save,
        ).pack(side="right")

        center_window(self, 680, 610, parent)
        self.grab_set()
        self.name_entry.focus_set()

    def _build_info_tab(self, default_folder_id: int | None) -> None:
        form = ctk.CTkScrollableFrame(self.tab_info, fg_color=COLORS["bg_card"], corner_radius=10)
        form.pack(fill="both", expand=True, padx=6, pady=6)
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Carpeta *", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 4)
        )
        folder_names = list(self._folder_map.keys()) or ["(Crea una carpeta primero)"]
        self.folder_menu = ctk.CTkOptionMenu(form, values=folder_names, height=34, corner_radius=8)
        self.folder_menu.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        target_fid = self.project["folder_id"] if self.project else default_folder_id
        if target_fid is not None:
            for f in self._folders:
                if int(f["id"]) == int(target_fid):
                    self.folder_menu.set(f["name"])
                    break

        ctk.CTkLabel(form, text="Nombre del proyecto *", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=2, column=0, sticky="ew", padx=(12, 6), pady=(2, 4)
        )
        ctk.CTkLabel(
            form, text="Nombre abreviado / Slug *", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=2, column=1, sticky="ew", padx=(6, 12), pady=(2, 4))

        self.name_entry = ctk.CTkEntry(form, placeholder_text="Ej. Proyecto Comunidades Loreto 2026", height=34, corner_radius=8)
        self.name_entry.grid(row=3, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))
        self.name_entry.bind("<KeyRelease>", self._auto_suggest_slug)

        self.slug_entry = ctk.CTkEntry(form, placeholder_text="Ej. LORETO-2026", height=34, corner_radius=8)
        self.slug_entry.grid(row=3, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))
        self.slug_entry.bind("<KeyRelease>", lambda _e: setattr(self, "_slug_touched", True))

        ctk.CTkLabel(form, text="Coordinador del proyecto", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=4, column=0, sticky="ew", padx=(12, 6), pady=(2, 4)
        )
        ctk.CTkLabel(form, text="Lugar(es) de intervención", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=4, column=1, sticky="ew", padx=(6, 12), pady=(2, 4)
        )

        self.coord_entry = ctk.CTkEntry(form, placeholder_text="Nombre del coordinador", height=34, corner_radius=8)
        self.coord_entry.grid(row=5, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))

        self.loc_entry = ctk.CTkEntry(form, placeholder_text="Ej. Iquitos, Nauta, Requena", height=34, corner_radius=8)
        self.loc_entry.grid(row=5, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))

        ctk.CTkLabel(form, text="Fecha de inicio", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=6, column=0, sticky="ew", padx=(12, 6), pady=(2, 4)
        )
        ctk.CTkLabel(form, text="Fecha final", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=6, column=1, sticky="ew", padx=(6, 12), pady=(2, 4)
        )

        self.start_picker = DatePickerField(
            form,
            initial_iso=self.project.get("start_date", "") if self.project else "",
            allow_clear=True,
            width=220,
        )
        self.start_picker.grid(row=7, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))

        self.end_picker = DatePickerField(
            form,
            initial_iso=self.project.get("end_date", "") if self.project else "",
            allow_clear=True,
            width=220,
        )
        self.end_picker.grid(row=7, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))

        ctk.CTkLabel(form, text="Descripción (opcional)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=8, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4)
        )
        self.desc_entry = ctk.CTkEntry(form, placeholder_text="Objetivo o notas del proyecto", height=34, corner_radius=8)
        self.desc_entry.grid(row=9, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12))

        if self.project:
            self.name_entry.insert(0, self.project.get("name", ""))
            self.slug_entry.insert(0, self.project.get("slug", ""))
            self.coord_entry.insert(0, self.project.get("coordinator", ""))
            self.loc_entry.insert(0, self.project.get("locations", ""))
            self.desc_entry.insert(0, self.project.get("description", ""))

    def _auto_suggest_slug(self, _event=None) -> None:
        if self._slug_touched:
            return
        suggested = slugify_text(self.name_entry.get())
        self.slug_entry.delete(0, "end")
        self.slug_entry.insert(0, suggested)

    def _build_indicators_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_ind, fg_color=COLORS["bg_card"], corner_radius=10)
        top.pack(fill="x", padx=6, pady=(6, 8))
        top.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top,
            text="Agrega indicadores y subindicadores propios de este proyecto",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=3, sticky="ew", padx=12, pady=(10, 6))

        ctk.CTkLabel(top, text="Código / N°", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=(12, 6)
        )
        ctk.CTkLabel(top, text="Nombre del indicador o subindicador *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(4, 12)
        )

        self.ind_code_entry = ctk.CTkEntry(top, placeholder_text="Ej. IND-1 o 1.1", width=110, height=34, corner_radius=8)
        self.ind_code_entry.grid(row=2, column=0, sticky="ew", padx=(12, 6), pady=(2, 6))

        self.ind_name_entry = ctk.CTkEntry(top, placeholder_text="Nombre del indicador o subindicador...", height=34, corner_radius=8)
        self.ind_name_entry.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(4, 12), pady=(2, 6))

        ctk.CTkLabel(top, text="Nivel / Padre:", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").grid(
            row=3, column=0, sticky="w", padx=(12, 6), pady=(0, 10)
        )
        self.ind_parent_menu = ctk.CTkOptionMenu(top, values=["Indicador principal"], height=32, corner_radius=8)
        self.ind_parent_menu.grid(row=3, column=1, sticky="ew", padx=4, pady=(0, 10))

        ctk.CTkButton(
            top,
            text="+ Agregar",
            width=96,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=self._add_indicator,
        ).grid(row=3, column=2, sticky="e", padx=(6, 12), pady=(0, 10))

        self.ind_scroll = ctk.CTkScrollableFrame(self.tab_ind, fg_color=COLORS["bg_card"], corner_radius=10)
        self.ind_scroll.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self._refresh_indicators()

    def _current_indicators(self) -> list[dict[str, Any]]:
        if self.project:
            return self.db.list_project_indicators(int(self.project["id"]))
        return list(self._pending_indicators)

    def _refresh_indicators(self) -> None:
        for child in self.ind_scroll.winfo_children():
            child.destroy()

        items = self._current_indicators()
        self._parent_map = {"Indicador principal": None}
        parent_options = ["Indicador principal"]
        for item in items:
            if item.get("parent_id") is None:
                lbl = f"Subindicador de: {item['display_label']}"
                self._parent_map[lbl] = item["id"]
                parent_options.append(lbl)
        self.ind_parent_menu.configure(values=parent_options)
        if self.ind_parent_menu.get() not in parent_options:
            self.ind_parent_menu.set("Indicador principal")

        if not items:
            ctk.CTkLabel(
                self.ind_scroll,
                text="Aún no hay indicadores en este proyecto.\nAgrega indicadores y subindicadores arriba para seleccionarlos al registrar actividades.",
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_muted"],
                justify="center",
            ).pack(pady=24)
            return

        for idx, ind in enumerate(items):
            is_sub = ind.get("parent_id") is not None
            row = ctk.CTkFrame(
                self.ind_scroll,
                fg_color=COLORS["bg_card_alt"] if idx % 2 else COLORS["bg_card"],
                corner_radius=8,
            )
            row.pack(fill="x", padx=(24 if is_sub else 6, 6), pady=2)

            ctk.CTkLabel(
                row,
                text=ind["display_label"],
                font=ctk.CTkFont(size=12, weight="normal" if is_sub else "bold"),
                text_color=COLORS["text_secondary"] if is_sub else COLORS["text_primary"],
                anchor="w",
            ).pack(side="left", fill="x", expand=True, padx=10, pady=7)

            ctk.CTkButton(
                row,
                text="🗑",
                width=30,
                height=26,
                corner_radius=6,
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["danger"],
                command=lambda _id=ind["id"]: self._delete_indicator(_id),
            ).pack(side="right", padx=6)

    def _add_indicator(self) -> None:
        code = self.ind_code_entry.get().strip()
        name = self.ind_name_entry.get().strip()
        if not name:
            messagebox.showwarning("Indicador", "Ingresa el nombre del indicador o subindicador.", parent=self)
            return
        parent_ref = self._parent_map.get(self.ind_parent_menu.get())

        if self.project:
            self.db.create_project_indicator(
                int(self.project["id"]),
                name,
                code=code,
                parent_id=int(parent_ref) if parent_ref is not None else None,
            )
        else:
            temp_id = f"tmp_{len(self._pending_indicators) + 1}"
            base = f"{code} — {name}" if code else name
            self._pending_indicators.append(
                {
                    "id": temp_id,
                    "parent_id": parent_ref,
                    "code": code,
                    "name": name,
                    "display_label": f"↳ {base}" if parent_ref else base,
                }
            )

        self.ind_code_entry.delete(0, "end")
        self.ind_name_entry.delete(0, "end")
        self._refresh_indicators()

    def _delete_indicator(self, ind_id: Any) -> None:
        if self.project:
            self.db.delete_project_indicator(int(ind_id))
        else:
            self._pending_indicators = [
                i for i in self._pending_indicators if i["id"] != ind_id and i.get("parent_id") != ind_id
            ]
        self._refresh_indicators()

    def _save(self) -> None:
        folder_id = self._folder_map.get(self.folder_menu.get())
        if not folder_id:
            messagebox.showwarning(
                "Carpeta requerida",
                "Debes crear al menos una carpeta antes de crear un proyecto.",
                parent=self,
            )
            return
        name = self.name_entry.get().strip()
        slug = self.slug_entry.get().strip()
        coord = self.coord_entry.get().strip()
        locs = self.loc_entry.get().strip()
        start_iso = self.start_picker.get_iso_or_empty()
        end_iso = self.end_picker.get_iso_or_empty()
        desc = self.desc_entry.get().strip()

        try:
            if self.project:
                self.db.update_project(
                    int(self.project["id"]),
                    folder_id,
                    name,
                    desc,
                    slug=slug,
                    coordinator=coord,
                    locations=locs,
                    start_date=start_iso,
                    end_date=end_iso,
                )
                saved_id = int(self.project["id"])
            else:
                saved_id = self.db.create_project(
                    folder_id,
                    name,
                    desc,
                    slug=slug,
                    coordinator=coord,
                    locations=locs,
                    start_date=start_iso,
                    end_date=end_iso,
                )
                # Persistir indicadores/subindicadores agregados en memoria
                tmp_to_real: dict[str, int] = {}
                for ind in self._pending_indicators:
                    if ind.get("parent_id") is None:
                        real_id = self.db.create_project_indicator(
                            saved_id, ind["name"], code=ind["code"], parent_id=None
                        )
                        tmp_to_real[str(ind["id"])] = real_id
                for ind in self._pending_indicators:
                    if ind.get("parent_id") is not None:
                        real_parent = tmp_to_real.get(str(ind["parent_id"]))
                        self.db.create_project_indicator(
                            saved_id, ind["name"], code=ind["code"], parent_id=real_parent
                        )
        except DatabaseError as exc:
            messagebox.showwarning("Validación", str(exc), parent=self)
            return

        if self.on_saved:
            self.on_saved(saved_id)
        self.destroy()


class SettingsModal(ctk.CTkToplevel):
    """Ventana unificada de Configuración, Logo, Recordatorios, Carpetas/Proyectos, Categorías, Nube y Respaldo."""

    def __init__(
        self,
        parent: ctk.CTk,
        db: DatabaseManager,
        *,
        initial_tab: str = "General",
        on_data_changed: Callable[[], None] | None = None,
        on_theme_changed: Callable[[str], None] | None = None,
        on_check_updates: Callable[[ctk.CTkToplevel], None] | None = None,
        on_reminders_changed: Callable[[], None] | None = None,
        on_test_reminder: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.on_data_changed = on_data_changed
        self.on_theme_changed = on_theme_changed
        self.on_check_updates = on_check_updates
        self.on_reminders_changed = on_reminders_changed
        self.on_test_reminder = on_test_reminder
        self._logo_preview_img: ctk.CTkImage | None = None
        self._sig_preview_img: ctk.CTkImage | None = None

        self.title("Configuración y Gestión — ReportFlow")
        self.resizable(True, True)
        self.minsize(780, 600)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        self.tabview = ctk.CTkTabview(wrapper, corner_radius=12)
        self.tabview.pack(fill="both", expand=True, padx=16, pady=(12, 10))

        self.tab_general = self.tabview.add("General")
        self.tab_reminders = self.tabview.add("Recordatorios")
        self.tab_org = self.tabview.add("Carpetas y Proyectos")
        self.tab_categories = self.tabview.add("Categorías")
        self.tab_backup = self.tabview.add("Nube y Respaldo")

        self._build_general_tab()
        self._build_reminders_tab()
        self._build_org_tab()
        self._build_categories_tab()
        self._build_backup_tab()

        tab_alias = {"Respaldo BD": "Nube y Respaldo"}
        target_tab = tab_alias.get(initial_tab, initial_tab)
        if target_tab in {"General", "Recordatorios", "Carpetas y Proyectos", "Categorías", "Nube y Respaldo"}:
            self.tabview.set(target_tab)

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(
            footer,
            text="Cerrar",
            width=110,
            height=34,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right")

        center_window(self, 820, 640, parent)
        self.grab_set()
        self.focus_force()

    def _notify_change(self) -> None:
        if self.on_data_changed:
            self.on_data_changed()

    # ------------------------------------------------------------------
    # Tab 1: General + Logo de empresa/organización + Actualizaciones
    # ------------------------------------------------------------------
    def _build_general_tab(self) -> None:
        settings = self.db.get_all_settings()

        card = ctk.CTkScrollableFrame(self.tab_general, fg_color=COLORS["bg_card"], corner_radius=10)
        card.pack(fill="both", expand=True, padx=8, pady=8)

        fields = [
            ("Nombre de la organización / institución", "org_name", "Ej. Dirección de Comunicaciones"),
            ("Responsable de informe (por defecto)", "author_name", "Abel Daza"),
            ("Cargo de responsable (por defecto)", "author_role", "Ej. Especialista en Comunicaciones"),
            ("Nombre de informe por defecto", "default_report_title", "Informe de Actividades"),
        ]
        self._setting_entries: dict[str, ctk.CTkEntry] = {}

        for label, key, placeholder in fields:
            ctk.CTkLabel(
                card, text=label, font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
            ).pack(fill="x", padx=16, pady=(10, 4))
            entry = ctk.CTkEntry(card, placeholder_text=placeholder, height=34, corner_radius=8)
            entry.insert(0, settings.get(key, ""))
            entry.pack(fill="x", padx=16)
            self._setting_entries[key] = entry

        # Logo de empresa u organización para informes
        ctk.CTkLabel(
            card,
            text="Logo de la empresa / organización (aparece en la esquina de Word, PDF y Excel)",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 6))

        logo_row = ctk.CTkFrame(card, fg_color=COLORS["bg_card_alt"], corner_radius=10)
        logo_row.pack(fill="x", padx=16, pady=(0, 8))

        self.logo_preview_label = ctk.CTkLabel(
            logo_row,
            text="Sin logo",
            width=120,
            height=54,
            fg_color=COLORS["bg_card"],
            corner_radius=8,
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
        )
        self.logo_preview_label.pack(side="left", padx=10, pady=8)

        logo_btns = ctk.CTkFrame(logo_row, fg_color="transparent")
        logo_btns.pack(side="left", fill="x", expand=True, padx=6)

        self.logo_status_label = ctk.CTkLabel(
            logo_btns,
            text="Sube una imagen PNG o JPG con el logo institucional.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.logo_status_label.pack(fill="x", pady=(0, 6))

        b_row = ctk.CTkFrame(logo_btns, fg_color="transparent")
        b_row.pack(fill="x")
        ctk.CTkButton(
            b_row,
            text="🖼  Subir logo",
            width=126,
            height=30,
            corner_radius=8,
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._upload_org_logo,
        ).pack(side="left")

        ctk.CTkButton(
            b_row,
            text="Quitar logo",
            width=96,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["danger"],
            command=self._clear_org_logo,
        ).pack(side="left", padx=(8, 0))

        self._refresh_logo_preview(settings.get("org_logo_path", ""))

        # Firma del responsable (aparece al final del informe junto al nombre y cargo)
        ctk.CTkLabel(
            card,
            text="Firma del responsable (aparece al final de Word, PDF y Excel junto a su nombre y cargo)",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(12, 6))

        sig_row = ctk.CTkFrame(card, fg_color=COLORS["bg_card_alt"], corner_radius=10)
        sig_row.pack(fill="x", padx=16, pady=(0, 8))

        self.sig_preview_label = ctk.CTkLabel(
            sig_row,
            text="Sin firma",
            width=120,
            height=54,
            fg_color=COLORS["bg_card"],
            corner_radius=8,
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
        )
        self.sig_preview_label.pack(side="left", padx=10, pady=8)

        sig_btns = ctk.CTkFrame(sig_row, fg_color="transparent")
        sig_btns.pack(side="left", fill="x", expand=True, padx=6)

        self.sig_status_label = ctk.CTkLabel(
            sig_btns,
            text="Sube una imagen PNG (preferiblemente fondo transparente) con la firma del responsable.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )
        self.sig_status_label.pack(fill="x", pady=(0, 6))

        sb_row = ctk.CTkFrame(sig_btns, fg_color="transparent")
        sb_row.pack(fill="x")
        ctk.CTkButton(
            sb_row,
            text="✍  Subir firma",
            width=126,
            height=30,
            corner_radius=8,
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._upload_author_signature,
        ).pack(side="left")

        ctk.CTkButton(
            sb_row,
            text="Quitar firma",
            width=96,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["danger"],
            command=self._clear_author_signature,
        ).pack(side="left", padx=(8, 0))

        self._refresh_sig_preview(settings.get("author_signature_path", ""))

        # Color de fondo de los cuadros / encabezados del informe
        ctk.CTkLabel(
            card,
            text="Color de fondo de los cuadros del informe (Word, PDF y Excel)",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(12, 6))

        color_row = ctk.CTkFrame(card, fg_color=COLORS["bg_card_alt"], corner_radius=10)
        color_row.pack(fill="x", padx=16, pady=(0, 8))

        initial_color = normalize_hex_color(settings.get("report_color"), "#1E3A5F")
        self.report_color_swatch = ctk.CTkFrame(
            color_row, width=36, height=30, corner_radius=6, fg_color=initial_color
        )
        self.report_color_swatch.pack(side="left", padx=(10, 8), pady=8)

        self.report_color_entry = ctk.CTkEntry(color_row, width=96, height=30, corner_radius=6)
        self.report_color_entry.insert(0, initial_color)
        self.report_color_entry.pack(side="left", padx=(0, 8), pady=8)
        self.report_color_entry.bind("<KeyRelease>", self._on_color_typed)

        ctk.CTkButton(
            color_row,
            text="🎨 Elegir color",
            width=116,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._pick_report_color,
        ).pack(side="left", padx=(0, 10), pady=8)

        presets = ("#1E3A5F", "#0F766E", "#1D4ED8", "#4338CA", "#166534", "#881337", "#7C2D12", "#334155")
        for hex_c in presets:
            ctk.CTkButton(
                color_row,
                text="",
                width=24,
                height=24,
                corner_radius=6,
                fg_color=hex_c,
                hover_color=hex_c,
                command=lambda _c=hex_c: self._set_report_color(_c),
            ).pack(side="left", padx=2, pady=8)

        ctk.CTkLabel(
            card, text="Tema de la interfaz", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).pack(fill="x", padx=16, pady=(12, 4))

        self.theme_menu = ctk.CTkOptionMenu(card, values=["Claro", "Oscuro"], height=34, width=180, corner_radius=8)
        self.theme_menu.set("Oscuro" if settings.get("theme", "Light").lower() == "dark" else "Claro")
        self.theme_menu.pack(anchor="w", padx=16)

        ctk.CTkFrame(card, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=16, pady=(14, 10))

        update_row = ctk.CTkFrame(card, fg_color="transparent")
        update_row.pack(fill="x", padx=16, pady=(0, 8))

        version_box = ctk.CTkFrame(update_row, fg_color="transparent")
        version_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            version_box,
            text=f"Versión instalada: v{APP_VERSION}",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            version_box,
            text="Actualizaciones automáticas activas",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkButton(
            update_row,
            text="Buscar actualizaciones",
            width=185,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._trigger_update_check,
        ).pack(side="right")

        ctk.CTkButton(
            card,
            text="Guardar configuración",
            width=180,
            height=38,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save_general_settings,
        ).pack(anchor="e", padx=16, pady=(12, 14))

    def _refresh_logo_preview(self, logo_path_str: str) -> None:
        p = Path(logo_path_str) if logo_path_str else None
        if p and p.exists() and p.is_file():
            try:
                pil = Image.open(p)
                pil.thumbnail((110, 48))
                self._logo_preview_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=pil.size)
                self.logo_preview_label.configure(image=self._logo_preview_img, text="")
                self.logo_status_label.configure(text=f"Logo cargado: {p.name}")
                return
            except Exception:
                pass
        self._logo_preview_img = None
        self.logo_preview_label.configure(image=None, text="Sin logo")
        self.logo_status_label.configure(text="Sube una imagen PNG o JPG con el logo institucional.")

    def _upload_org_logo(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title="Seleccionar logo de empresa u organización",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp"), ("Todos los archivos", "*.*")],
        )
        if not selected:
            return
        try:
            saved = save_org_logo(selected)
            self.db.set_setting("org_logo_path", str(saved))
            self._refresh_logo_preview(str(saved))
        except Exception as exc:
            messagebox.showerror("Error al cargar logo", str(exc), parent=self)

    def _clear_org_logo(self) -> None:
        self.db.set_setting("org_logo_path", "")
        self._refresh_logo_preview("")

    def _refresh_sig_preview(self, sig_path_str: str) -> None:
        p = Path(sig_path_str) if sig_path_str else None
        if p and p.exists() and p.is_file():
            try:
                pil = Image.open(p)
                pil.thumbnail((110, 48))
                self._sig_preview_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=pil.size)
                self.sig_preview_label.configure(image=self._sig_preview_img, text="")
                self.sig_status_label.configure(text=f"Firma cargada: {p.name}")
                return
            except Exception:
                pass
        self._sig_preview_img = None
        self.sig_preview_label.configure(image=None, text="Sin firma")
        self.sig_status_label.configure(
            text="Sube una imagen PNG (preferiblemente fondo transparente) con la firma del responsable."
        )

    def _upload_author_signature(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title="Seleccionar imagen de firma del responsable",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp"), ("Todos los archivos", "*.*")],
        )
        if not selected:
            return
        try:
            saved = save_author_signature(selected)
            self.db.set_setting("author_signature_path", str(saved))
            self._refresh_sig_preview(str(saved))
        except Exception as exc:
            messagebox.showerror("Error al cargar firma", str(exc), parent=self)

    def _clear_author_signature(self) -> None:
        self.db.set_setting("author_signature_path", "")
        self._refresh_sig_preview("")

    def _set_report_color(self, hex_color: str) -> None:
        norm = normalize_hex_color(hex_color)
        self.report_color_entry.delete(0, "end")
        self.report_color_entry.insert(0, norm)
        self.report_color_swatch.configure(fg_color=norm)

    def _on_color_typed(self, _event=None) -> None:
        raw = self.report_color_entry.get().strip()
        norm = normalize_hex_color(raw, "")
        if norm:
            self.report_color_swatch.configure(fg_color=norm)

    def _pick_report_color(self) -> None:
        current = normalize_hex_color(self.report_color_entry.get())
        chosen = colorchooser.askcolor(color=current, title="Color de fondo de los cuadros", parent=self)
        if chosen and chosen[1]:
            self._set_report_color(chosen[1])

    def _trigger_update_check(self) -> None:
        if self.on_check_updates:
            self.on_check_updates(self)

    def _save_general_settings(self) -> None:
        theme_mode = "Dark" if self.theme_menu.get() == "Oscuro" else "Light"
        updates = {
            "org_name": self._setting_entries["org_name"].get().strip(),
            "author_name": self._setting_entries["author_name"].get().strip() or "Abel Daza",
            "author_role": self._setting_entries["author_role"].get().strip(),
            "report_color": normalize_hex_color(self.report_color_entry.get()),
            "default_report_title": self._setting_entries["default_report_title"].get().strip()
            or "Informe de Actividades",
            "theme": theme_mode,
        }
        self.db.update_settings(updates)
        if self.on_theme_changed:
            self.on_theme_changed(theme_mode)
        self._notify_change()
        messagebox.showinfo("Guardado", "Configuración actualizada correctamente.", parent=self)

    # ------------------------------------------------------------------
    # Tab 2: Recordatorios diarios (con sonido)
    # ------------------------------------------------------------------
    def _build_reminders_tab(self) -> None:
        settings = self.db.get_all_settings()

        card = ctk.CTkFrame(self.tab_reminders, fg_color=COLORS["bg_card"], corner_radius=10)
        card.pack(fill="both", expand=True, padx=8, pady=8)

        ctk.CTkLabel(
            card,
            text="Recordatorios diarios de reporte",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))

        ctk.CTkLabel(
            card,
            text="ReportFlow te avisará con sonido durante el día si aún no registras actividades, y podrás omitirlo si no tienes nada hoy.",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 12))

        toggles = ctk.CTkFrame(card, fg_color="transparent")
        toggles.pack(fill="x", padx=18, pady=(0, 12))

        self.rem_enabled_var = ctk.BooleanVar(
            value=str(settings.get("reminders_enabled", "1")).strip() in {"1", "true", "True"}
        )
        ctk.CTkSwitch(
            toggles,
            text="Activar notificaciones diarias",
            variable=self.rem_enabled_var,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._update_reminder_preview,
        ).pack(side="left")

        self.rem_sound_var = ctk.BooleanVar(
            value=str(settings.get("reminders_sound", "1")).strip() in {"1", "true", "True"}
        )
        ctk.CTkSwitch(
            toggles,
            text="Reproducir sonido",
            variable=self.rem_sound_var,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(side="left", padx=(24, 0))

        grid_box = ctk.CTkFrame(card, fg_color="transparent")
        grid_box.pack(fill="x", padx=18, pady=(0, 10))
        grid_box.grid_columnconfigure(0, weight=1)
        grid_box.grid_columnconfigure(1, weight=1)
        grid_box.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(grid_box, text="Veces al día", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=(0, 8), pady=(0, 4)
        )
        ctk.CTkLabel(grid_box, text="Hora inicio (HH:MM)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=0, column=1, sticky="ew", padx=4, pady=(0, 4)
        )
        ctk.CTkLabel(grid_box, text="Hora fin (HH:MM)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
            row=0, column=2, sticky="ew", padx=(8, 0), pady=(0, 4)
        )

        self.rem_count_menu = ctk.CTkOptionMenu(
            grid_box,
            values=["1", "2", "3", "4", "5", "6"],
            height=34,
            corner_radius=8,
            command=lambda _v: self._update_reminder_preview(),
        )
        saved_count = str(settings.get("reminders_per_day", "2"))
        self.rem_count_menu.set(saved_count if saved_count in {"1", "2", "3", "4", "5", "6"} else "2")
        self.rem_count_menu.grid(row=1, column=0, sticky="ew", padx=(0, 8))

        self.rem_start_entry = ctk.CTkEntry(grid_box, height=34, corner_radius=8)
        self.rem_start_entry.insert(0, settings.get("reminders_start_hour", "09:00"))
        self.rem_start_entry.grid(row=1, column=1, sticky="ew", padx=4)
        self.rem_start_entry.bind("<KeyRelease>", lambda _e: self._update_reminder_preview())

        self.rem_end_entry = ctk.CTkEntry(grid_box, height=34, corner_radius=8)
        self.rem_end_entry.insert(0, settings.get("reminders_end_hour", "18:00"))
        self.rem_end_entry.grid(row=1, column=2, sticky="ew", padx=(8, 0))
        self.rem_end_entry.bind("<KeyRelease>", lambda _e: self._update_reminder_preview())

        ctk.CTkLabel(
            card,
            text="Horarios exactos personalizados (opcional, separados por coma, ej. 10:30, 15:00, 17:30):",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(8, 4))

        self.rem_custom_entry = ctk.CTkEntry(
            card,
            placeholder_text="Dejar vacío para distribuir automáticamente entre hora inicio y fin",
            height=34,
            corner_radius=8,
        )
        self.rem_custom_entry.insert(0, settings.get("reminders_custom_times", ""))
        self.rem_custom_entry.pack(fill="x", padx=18, pady=(0, 12))
        self.rem_custom_entry.bind("<KeyRelease>", lambda _e: self._update_reminder_preview())

        self.rem_preview_label = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(size=12),
            fg_color=COLORS["bg_card_alt"],
            text_color=COLORS["sky"],
            corner_radius=8,
            padx=12,
            pady=10,
            anchor="w",
        )
        self.rem_preview_label.pack(fill="x", padx=18, pady=(0, 16))
        self._update_reminder_preview()

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(4, 16))

        ctk.CTkButton(
            btn_row,
            text="🔔  Probar notificación ahora",
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._test_reminder_now,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="Guardar recordatorios",
            width=180,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save_reminders,
        ).pack(side="right")

    def _update_reminder_preview(self) -> None:
        if not self.rem_enabled_var.get():
            self.rem_preview_label.configure(text="Los recordatorios diarios están desactivados.")
            return
        slots = compute_daily_schedule(
            count_per_day=int(self.rem_count_menu.get()),
            start_hour=self.rem_start_entry.get().strip(),
            end_hour=self.rem_end_entry.get().strip(),
            custom_times=self.rem_custom_entry.get().strip(),
        )
        self.rem_preview_label.configure(
            text=f"Horarios programados para hoy ({len(slots)} aviso(s)):   " + "   ·   ".join(slots)
        )

    def _test_reminder_now(self) -> None:
        if self.on_test_reminder:
            self.on_test_reminder()

    def _save_reminders(self) -> None:
        self.db.update_settings(
            {
                "reminders_enabled": "1" if self.rem_enabled_var.get() else "0",
                "reminders_sound": "1" if self.rem_sound_var.get() else "0",
                "reminders_per_day": self.rem_count_menu.get(),
                "reminders_start_hour": self.rem_start_entry.get().strip() or "09:00",
                "reminders_end_hour": self.rem_end_entry.get().strip() or "18:00",
                "reminders_custom_times": self.rem_custom_entry.get().strip(),
            }
        )
        self._update_reminder_preview()
        if self.on_reminders_changed:
            self.on_reminders_changed()
        messagebox.showinfo("Recordatorios guardados", "Tu programación de recordatorios fue actualizada.", parent=self)

    # ------------------------------------------------------------------
    # Tab 3: Carpetas y Proyectos
    # ------------------------------------------------------------------
    def _build_org_tab(self) -> None:
        toolbar = ctk.CTkFrame(self.tab_org, fg_color="transparent")
        toolbar.pack(fill="x", padx=8, pady=(6, 8))

        ctk.CTkButton(
            toolbar,
            text="+ Nueva Carpeta",
            height=34,
            corner_radius=8,
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._add_folder,
        ).pack(side="left")

        ctk.CTkButton(
            toolbar,
            text="+ Nuevo Proyecto",
            height=34,
            corner_radius=8,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._add_project,
        ).pack(side="left", padx=(8, 0))

        self.org_scroll = ctk.CTkScrollableFrame(self.tab_org, fg_color=COLORS["bg_card"], corner_radius=10)
        self.org_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._refresh_org_list()

    def _refresh_org_list(self) -> None:
        for child in self.org_scroll.winfo_children():
            child.destroy()

        folders = self.db.list_folders()
        if not folders:
            ctk.CTkLabel(
                self.org_scroll,
                text="Aún no has creado carpetas. Haz clic en «+ Nueva Carpeta» para empezar.",
                text_color=COLORS["text_muted"],
            ).pack(pady=24)
            return

        for folder in folders:
            fid = int(folder["id"])
            f_card = ctk.CTkFrame(
                self.org_scroll,
                fg_color=COLORS["bg_card_alt"],
                corner_radius=10,
                border_width=1,
                border_color=COLORS["border"],
            )
            f_card.pack(fill="x", padx=8, pady=6)

            top = ctk.CTkFrame(f_card, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(10, 6))

            info = f"📁 {folder['name']}  ({folder['project_count']} proyectos · {folder['activity_count']} actividades)"
            ctk.CTkLabel(
                top,
                text=info,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).pack(side="left", fill="x", expand=True)

            ctk.CTkButton(
                top,
                text="Editar",
                width=64,
                height=26,
                fg_color=COLORS["bg_hover"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["text_primary"],
                command=lambda _f=folder: self._edit_folder(_f),
            ).pack(side="right", padx=(4, 0))

            ctk.CTkButton(
                top,
                text="Eliminar",
                width=70,
                height=26,
                fg_color=COLORS["danger"],
                hover_color=COLORS["danger_hover"],
                command=lambda _f=folder: self._delete_folder(_f),
            ).pack(side="right")

            projects = self.db.list_projects(folder_id=fid)
            if not projects:
                ctk.CTkLabel(
                    f_card,
                    text="Sin proyectos en esta carpeta.",
                    font=ctk.CTkFont(size=11),
                    text_color=COLORS["text_muted"],
                    anchor="w",
                ).pack(fill="x", padx=24, pady=(0, 8))
            else:
                for proj in projects:
                    prow = ctk.CTkFrame(f_card, fg_color="transparent")
                    prow.pack(fill="x", padx=(24, 12), pady=2)
                    slug_txt = f" [{proj['slug']}]" if proj.get("slug") else ""
                    ctk.CTkLabel(
                        prow,
                        text=f"↳ {proj['name']}{slug_txt}  ({proj['activity_count']} act. · {proj['indicator_count']} ind.)",
                        font=ctk.CTkFont(size=12),
                        text_color=COLORS["text_secondary"],
                        anchor="w",
                    ).pack(side="left", fill="x", expand=True)

                    ctk.CTkButton(
                        prow,
                        text="Editar",
                        width=58,
                        height=24,
                        fg_color="transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["text_primary"],
                        command=lambda _p=proj: self._edit_project(_p),
                    ).pack(side="right", padx=(4, 0))

                    ctk.CTkButton(
                        prow,
                        text="Eliminar",
                        width=64,
                        height=24,
                        fg_color="transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["danger"],
                        command=lambda _p=proj: self._delete_project(_p),
                    ).pack(side="right")

                ctk.CTkFrame(f_card, height=6, fg_color="transparent").pack()

    def _add_folder(self) -> None:
        QuickFolderDialog(self, self.db, on_saved=lambda _: self._after_org_change())

    def _edit_folder(self, folder: dict[str, Any]) -> None:
        QuickFolderDialog(self, self.db, folder=folder, on_saved=lambda _: self._after_org_change())

    def _delete_folder(self, folder: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Confirmar eliminación",
            f"¿Eliminar la carpeta «{folder['name']}»?\n\n"
            f"Esto también eliminará sus {folder['project_count']} proyecto(s) y "
            f"{folder['activity_count']} actividad(es).",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_folder(int(folder["id"]))
            self._after_org_change()
        except DatabaseError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def _add_project(self) -> None:
        if not self.db.list_folders():
            messagebox.showinfo(
                "Crea una carpeta",
                "Primero crea al menos una carpeta para organizar tus proyectos.",
                parent=self,
            )
            return
        QuickProjectDialog(self, self.db, on_saved=lambda _: self._after_org_change())

    def _edit_project(self, project: dict[str, Any]) -> None:
        QuickProjectDialog(self, self.db, project=project, on_saved=lambda _: self._after_org_change())

    def _delete_project(self, project: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Confirmar eliminación",
            f"¿Eliminar el proyecto «{project['name']}» y sus {project['activity_count']} actividad(es)?",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_project(int(project["id"]))
            self._after_org_change()
        except DatabaseError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def _after_org_change(self) -> None:
        self._refresh_org_list()
        self._notify_change()

    # ------------------------------------------------------------------
    # Tab 4: Categorías
    # ------------------------------------------------------------------
    def _build_categories_tab(self) -> None:
        add_row = ctk.CTkFrame(self.tab_categories, fg_color="transparent")
        add_row.pack(fill="x", padx=8, pady=(6, 8))

        self.new_cat_entry = ctk.CTkEntry(
            add_row,
            placeholder_text="Nombre de nueva categoría / tipo de actividad...",
            height=36,
            corner_radius=8,
        )
        self.new_cat_entry.pack(side="left", fill="x", expand=True)
        self.new_cat_entry.bind("<Return>", lambda _e: self._add_category())

        ctk.CTkButton(
            add_row,
            text="+ Agregar",
            width=110,
            height=36,
            corner_radius=8,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._add_category,
        ).pack(side="left", padx=(8, 0))

        self.cat_scroll = ctk.CTkScrollableFrame(
            self.tab_categories, fg_color=COLORS["bg_card"], corner_radius=10
        )
        self.cat_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._refresh_categories_list()

    def _refresh_categories_list(self) -> None:
        for child in self.cat_scroll.winfo_children():
            child.destroy()

        categories = self.db.list_categories()
        for idx, cat in enumerate(categories):
            bg = COLORS["bg_card_alt"] if idx % 2 else COLORS["bg_card"]
            row = ctk.CTkFrame(self.cat_scroll, fg_color=bg, corner_radius=8)
            row.pack(fill="x", padx=6, pady=2)

            ctk.CTkLabel(
                row,
                text=f"{cat['name']}  ({cat['activity_count']} actividades)",
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).pack(side="left", fill="x", expand=True, padx=10, pady=8)

            ctk.CTkButton(
                row,
                text="Renombrar",
                width=84,
                height=26,
                fg_color=COLORS["bg_hover"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["text_primary"],
                command=lambda _c=cat: self._rename_category(_c),
            ).pack(side="right", padx=(4, 8), pady=5)

            ctk.CTkButton(
                row,
                text="Eliminar",
                width=70,
                height=26,
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["danger"],
                command=lambda _c=cat: self._delete_category(_c),
            ).pack(side="right", pady=5)

    def _add_category(self) -> None:
        name = self.new_cat_entry.get().strip()
        if not name:
            return
        try:
            self.db.create_category(name)
            self.new_cat_entry.delete(0, "end")
            self._refresh_categories_list()
            self._notify_change()
        except DatabaseError as exc:
            messagebox.showwarning("Categoría", str(exc), parent=self)

    def _rename_category(self, category: dict[str, Any]) -> None:
        dialog = ctk.CTkInputDialog(
            text=f"Nuevo nombre para «{category['name']}»:",
            title="Renombrar categoría",
        )
        new_name = dialog.get_input()
        if new_name is None or not new_name.strip():
            return
        try:
            self.db.update_category(int(category["id"]), new_name.strip())
            self._refresh_categories_list()
            self._notify_change()
        except DatabaseError as exc:
            messagebox.showwarning("Categoría", str(exc), parent=self)

    def _delete_category(self, category: dict[str, Any]) -> None:
        confirmed = messagebox.askyesno(
            "Eliminar categoría",
            f"¿Eliminar la categoría «{category['name']}»?",
            parent=self,
        )
        if not confirmed:
            return
        try:
            self.db.delete_category(int(category["id"]))
            self._refresh_categories_list()
            self._notify_change()
        except DatabaseError as exc:
            messagebox.showwarning("No se pudo eliminar", str(exc), parent=self)

    # ------------------------------------------------------------------
    # Tab 5: Sincronización en la Nube (Google Drive / OneDrive) y Respaldo BD
    # ------------------------------------------------------------------
    def _build_backup_tab(self) -> None:
        settings = self.db.get_all_settings()
        card = ctk.CTkScrollableFrame(self.tab_backup, fg_color=COLORS["bg_card"], corner_radius=10)
        card.pack(fill="both", expand=True, padx=8, pady=8)

        # Sección Nube
        ctk.CTkLabel(
            card,
            text="☁  Sincronización de informes en la nube (Google Drive / OneDrive / Dropbox)",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 4))

        ctk.CTkLabel(
            card,
            text="Selecciona tu carpeta sincronizada en la nube para guardar automáticamente una copia de cada informe Word, PDF o Excel generado.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 8))

        cloud_row = ctk.CTkFrame(card, fg_color="transparent")
        cloud_row.pack(fill="x", padx=16, pady=(0, 8))

        self.cloud_dir_entry = ctk.CTkEntry(
            cloud_row,
            placeholder_text="Ej. G:\\Mi unidad  o  C:\\Users\\...\\OneDrive",
            height=34,
            corner_radius=8,
        )
        self.cloud_dir_entry.insert(0, settings.get("cloud_sync_dir", ""))
        self.cloud_dir_entry.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            cloud_row,
            text="Examinar",
            width=84,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._browse_cloud_dir,
        ).pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            cloud_row,
            text="Detectar",
            width=82,
            height=34,
            corner_radius=8,
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=self._auto_detect_cloud,
        ).pack(side="left", padx=(6, 0))

        cloud_opts = ctk.CTkFrame(card, fg_color="transparent")
        cloud_opts.pack(fill="x", padx=16, pady=(0, 10))

        self.cloud_auto_var = ctk.BooleanVar(
            value=str(settings.get("cloud_auto_copy", "0")).strip() in {"1", "true", "True"}
        )
        ctk.CTkSwitch(
            cloud_opts,
            text="Copiar automáticamente los informes generados a la nube",
            variable=self.cloud_auto_var,
            font=ctk.CTkFont(size=12),
        ).pack(side="left")

        ctk.CTkButton(
            cloud_opts,
            text="Guardar nube",
            width=120,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save_cloud_settings,
        ).pack(side="right")

        ctk.CTkFrame(card, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=16, pady=12)

        # Sección Bóveda Cifrada Desktop <-> Móvil (AES-256-GCM)
        ctk.CTkLabel(
            card,
            text="🔐  Sincronización segura Desktop ↔ Móvil (Bóveda AES-256-GCM)",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))

        ctk.CTkLabel(
            card,
            text=(
                "Cifra tus carpetas, proyectos, indicadores y actividades con AES-256-GCM en "
                "ReportFlow_Sync\\reportflow_sync.rfvault dentro de tu carpeta de nube. "
                "Usa la misma contraseña/PIN en la app móvil (APK) para sincronizar sin riesgo de manipulación externa."
            ),
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            wraplength=700,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 8))

        vault_row = ctk.CTkFrame(card, fg_color="transparent")
        vault_row.pack(fill="x", padx=16, pady=(0, 8))

        self.vault_pass_entry = ctk.CTkEntry(
            vault_row,
            placeholder_text="Contraseña o PIN de bóveda (mín. 4 caracteres)",
            show="•",
            height=34,
            corner_radius=8,
        )
        self.vault_pass_entry.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            vault_row,
            text="🔄  Sincronizar ahora",
            width=152,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._sync_vault_now,
        ).pack(side="left", padx=(8, 0))

        vault_sub = ctk.CTkFrame(card, fg_color="transparent")
        vault_sub.pack(fill="x", padx=16, pady=(0, 6))

        ctk.CTkButton(
            vault_sub,
            text="↑ Solo exportar bóveda",
            width=165,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._export_vault_only,
        ).pack(side="left")

        ctk.CTkButton(
            vault_sub,
            text="↓ Solo importar del móvil",
            width=175,
            height=30,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._import_vault_only,
        ).pack(side="left", padx=(8, 0))

        ctk.CTkFrame(card, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=16, pady=12)

        # Sección Base de datos local
        ctk.CTkLabel(
            card,
            text="Base de datos SQLite local y respaldos",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))

        path_box = ctk.CTkEntry(card, height=34, corner_radius=8)
        path_box.insert(0, str(self.db.db_path))
        path_box.configure(state="readonly")
        path_box.pack(fill="x", padx=16, pady=(0, 8))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkButton(
            btn_row,
            text="💾  Crear respaldo (.db)",
            height=38,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._backup_db,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="♻  Restaurar respaldo (.db)",
            height=38,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._restore_db,
        ).pack(side="left", padx=(10, 0))

        ctk.CTkButton(
            btn_row,
            text="📂  Abrir carpeta de datos",
            height=38,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=lambda: open_evidence(str(self.db.db_path.parent)),
        ).pack(side="left", padx=(10, 0))

    def _browse_cloud_dir(self) -> None:
        folder = filedialog.askdirectory(parent=self, title="Seleccionar carpeta de Google Drive / OneDrive / Nube")
        if folder:
            self.cloud_dir_entry.delete(0, "end")
            self.cloud_dir_entry.insert(0, folder)

    def _auto_detect_cloud(self) -> None:
        found = detect_cloud_folders()
        if not found:
            messagebox.showinfo(
                "Nube no detectada",
                "No se detectó automáticamente Google Drive ni OneDrive. Usa «Examinar» para elegir tu carpeta.",
                parent=self,
            )
            return
        label, path = found[0]
        self.cloud_dir_entry.delete(0, "end")
        self.cloud_dir_entry.insert(0, str(path))
        self.cloud_auto_var.set(True)
        messagebox.showinfo("Carpeta detectada", f"Se detectó {label}:\n{path}", parent=self)

    def _save_cloud_settings(self) -> None:
        cloud_dir = self.cloud_dir_entry.get().strip()
        if self.cloud_auto_var.get() and (not cloud_dir or not Path(cloud_dir).exists()):
            messagebox.showwarning(
                "Carpeta inválida",
                "Selecciona una carpeta de nube existente antes de activar la sincronización automática.",
                parent=self,
            )
            return
        self.db.update_settings(
            {
                "cloud_sync_dir": cloud_dir,
                "cloud_auto_copy": "1" if self.cloud_auto_var.get() else "0",
            }
        )
        messagebox.showinfo("Sincronización guardada", "Configuración de nube actualizada correctamente.", parent=self)

    def _get_vault_inputs(self) -> tuple[str, str] | None:
        cloud_dir = self.cloud_dir_entry.get().strip()
        if not cloud_dir or not Path(cloud_dir).exists():
            messagebox.showwarning(
                "Carpeta de nube requerida",
                "Selecciona o detecta primero tu carpeta de Google Drive / OneDrive arriba.",
                parent=self,
            )
            return None
        password = self.vault_pass_entry.get()
        if len(password) < 4:
            messagebox.showwarning(
                "Contraseña o PIN requerido",
                "Ingresa una contraseña o PIN de al menos 4 caracteres para cifrar/descifrar la bóveda.",
                parent=self,
            )
            self.vault_pass_entry.focus_set()
            return None
        self.db.set_setting("cloud_sync_dir", cloud_dir)
        return cloud_dir, password

    def _sync_vault_now(self) -> None:
        inputs = self._get_vault_inputs()
        if not inputs:
            return
        cloud_dir, password = inputs
        try:
            saved_path, stats = sync_db_with_vault(self.db, cloud_dir, password)
            self._refresh_org_list()
            self._refresh_categories_list()
            self._notify_change()
            messagebox.showinfo(
                "Sincronización completada",
                f"Bóveda cifrada AES-256 actualizada en:\n{saved_path}\n\n"
                f"Importados desde el móvil:\n"
                f"• Carpetas nuevas: {stats['folders_added']}\n"
                f"• Proyectos nuevos: {stats['projects_added']}\n"
                f"• Actividades nuevas: {stats['activities_added']}\n"
                f"• Actividades actualizadas: {stats['activities_updated']}",
                parent=self,
            )
        except VaultSecurityError as exc:
            messagebox.showerror("Seguridad de bóveda", str(exc), parent=self)
        except Exception as exc:
            messagebox.showerror("Error de sincronización", str(exc), parent=self)

    def _export_vault_only(self) -> None:
        inputs = self._get_vault_inputs()
        if not inputs:
            return
        cloud_dir, password = inputs
        try:
            saved_path = export_db_to_vault(self.db, cloud_dir, password)
            messagebox.showinfo(
                "Bóveda exportada",
                f"Archivo cifrado AES-256 guardado en:\n{saved_path}",
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror("Error al exportar", str(exc), parent=self)

    def _import_vault_only(self) -> None:
        inputs = self._get_vault_inputs()
        if not inputs:
            return
        cloud_dir, password = inputs
        try:
            stats = import_vault_to_db(self.db, cloud_dir, password)
            self._refresh_org_list()
            self._refresh_categories_list()
            self._notify_change()
            messagebox.showinfo(
                "Importación completada",
                f"Datos fusionados desde {get_vault_path(cloud_dir)}:\n\n"
                f"• Carpetas nuevas: {stats['folders_added']}\n"
                f"• Proyectos nuevos: {stats['projects_added']}\n"
                f"• Actividades nuevas: {stats['activities_added']}\n"
                f"• Actividades actualizadas: {stats['activities_updated']}",
                parent=self,
            )
        except FileNotFoundError as exc:
            messagebox.showinfo("Sin bóveda", str(exc), parent=self)
        except VaultSecurityError as exc:
            messagebox.showerror("Seguridad de bóveda", str(exc), parent=self)
        except Exception as exc:
            messagebox.showerror("Error al importar", str(exc), parent=self)

    def _backup_db(self) -> None:
        suggested = f"ReportFlow_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar respaldo de base de datos",
            initialfile=suggested,
            defaultextension=".db",
            filetypes=[("Base de datos SQLite", "*.db"), ("Todos los archivos", "*.*")],
        )
        if not dest:
            return
        try:
            saved = self.db.backup_database(dest)
            messagebox.showinfo(
                "Respaldo creado",
                f"La base de datos se respaldó correctamente en:\n{saved}",
                parent=self,
            )
        except Exception as exc:
            messagebox.showerror("Error de respaldo", str(exc), parent=self)

    def _restore_db(self) -> None:
        src = filedialog.askopenfilename(
            parent=self,
            title="Seleccionar respaldo de ReportFlow",
            filetypes=[("Base de datos SQLite", "*.db"), ("Todos los archivos", "*.*")],
        )
        if not src:
            return

        confirmed = messagebox.askyesno(
            "Confirmar restauración",
            "¿Deseas reemplazar los datos actuales con este respaldo?\n\n"
            "Se creará automáticamente una copia de seguridad preventiva antes de restaurar.",
            parent=self,
        )
        if not confirmed:
            return

        try:
            self.db.restore_database(src)
            self._refresh_org_list()
            self._refresh_categories_list()
            self._notify_change()
            messagebox.showinfo(
                "Restauración completada",
                "La base de datos se restauró correctamente.",
                parent=self,
            )
        except DatabaseError as exc:
            messagebox.showerror("Respaldo inválido", str(exc), parent=self)
        except Exception as exc:
            messagebox.showerror("Error al restaurar", str(exc), parent=self)
