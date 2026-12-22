"""Modales de configuración, gestión de carpetas/proyectos, categorías y respaldo BD."""

from __future__ import annotations

from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any, Callable

import customtkinter as ctk

from database.db_manager import DatabaseError, DatabaseManager
from ui.theme import COLORS, center_window
from utils.helpers import apply_window_icon, open_evidence
from utils.reminders import compute_daily_schedule
from utils.version import APP_VERSION, GITHUB_REPO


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
    """Diálogo rápido para crear o editar un proyecto dentro de una carpeta."""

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
        self.project = project
        self.on_saved = on_saved

        self._folders = self.db.list_folders()
        self._folder_map = {f["name"]: int(f["id"]) for f in self._folders}

        self.title(("Editar Proyecto" if project else "Nuevo Proyecto") + " — ReportFlow")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        container = ctk.CTkFrame(self, fg_color=COLORS["bg_card"], corner_radius=12)
        container.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            container,
            text="Carpeta *",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 4))

        folder_names = list(self._folder_map.keys()) or ["(Crea una carpeta primero)"]
        self.folder_menu = ctk.CTkOptionMenu(
            container,
            values=folder_names,
            height=36,
            corner_radius=8,
        )
        self.folder_menu.pack(fill="x", padx=14, pady=(0, 10))

        target_fid = project["folder_id"] if project else default_folder_id
        if target_fid is not None:
            for f in self._folders:
                if int(f["id"]) == int(target_fid):
                    self.folder_menu.set(f["name"])
                    break

        ctk.CTkLabel(
            container,
            text="Nombre del proyecto *",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(2, 4))

        self.name_entry = ctk.CTkEntry(
            container,
            placeholder_text="Ej. Campaña Loreto 2026",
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
            placeholder_text="Breve descripción del proyecto",
            height=36,
            corner_radius=8,
        )
        self.desc_entry.pack(fill="x", padx=14, pady=(0, 16))

        if project:
            self.name_entry.insert(0, project.get("name", ""))
            self.desc_entry.insert(0, project.get("description", ""))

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

        center_window(self, 460, 320, parent)
        self.grab_set()
        self.name_entry.focus_set()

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
        desc = self.desc_entry.get().strip()
        try:
            if self.project:
                self.db.update_project(int(self.project["id"]), folder_id, name, desc)
                saved_id = int(self.project["id"])
            else:
                saved_id = self.db.create_project(folder_id, name, desc)
        except DatabaseError as exc:
            messagebox.showwarning("Validación", str(exc), parent=self)
            return

        if self.on_saved:
            self.on_saved(saved_id)
        self.destroy()


class SettingsModal(ctk.CTkToplevel):
    """Ventana unificada de Configuración, Carpetas/Proyectos, Categorías y Respaldo."""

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

        self.title("Configuración y Gestión — ReportFlow")
        self.resizable(True, True)
        self.minsize(740, 560)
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
        self.tab_backup = self.tabview.add("Respaldo BD")

        self._build_general_tab()
        self._build_reminders_tab()
        self._build_org_tab()
        self._build_categories_tab()
        self._build_backup_tab()

        if initial_tab in {"General", "Recordatorios", "Carpetas y Proyectos", "Categorías", "Respaldo BD"}:
            self.tabview.set(initial_tab)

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

        center_window(self, 780, 580, parent)
        self.grab_set()
        self.focus_force()

    def _notify_change(self) -> None:
        if self.on_data_changed:
            self.on_data_changed()

    # ------------------------------------------------------------------
    # Tab 1: General
    # ------------------------------------------------------------------
    def _build_general_tab(self) -> None:
        settings = self.db.get_all_settings()

        card = ctk.CTkFrame(self.tab_general, fg_color=COLORS["bg_card"], corner_radius=10)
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
                card,
                text=label,
                font=ctk.CTkFont(size=12, weight="bold"),
                anchor="w",
            ).pack(fill="x", padx=18, pady=(14, 4))
            entry = ctk.CTkEntry(card, placeholder_text=placeholder, height=36, corner_radius=8)
            entry.insert(0, settings.get(key, ""))
            entry.pack(fill="x", padx=18)
            self._setting_entries[key] = entry

        ctk.CTkLabel(
            card,
            text="Tema de la interfaz",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))

        self.theme_menu = ctk.CTkOptionMenu(
            card,
            values=["Claro", "Oscuro"],
            height=36,
            width=180,
            corner_radius=8,
        )
        self.theme_menu.set("Oscuro" if settings.get("theme", "Light").lower() == "dark" else "Claro")
        self.theme_menu.pack(anchor="w", padx=18)

        ctk.CTkFrame(card, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=18, pady=(18, 12))

        update_row = ctk.CTkFrame(card, fg_color="transparent")
        update_row.pack(fill="x", padx=18, pady=(0, 8))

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
            text=f"Repositorio: github.com/{GITHUB_REPO}",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkButton(
            update_row,
            text="🔄  Buscar actualizaciones",
            width=190,
            height=34,
            corner_radius=8,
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
        ).pack(anchor="e", padx=18, pady=(14, 16))

    def _trigger_update_check(self) -> None:
        if self.on_check_updates:
            self.on_check_updates(self)

    # ------------------------------------------------------------------
    # Tab 1B: Recordatorios diarios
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
            text="ReportFlow te preguntará durante el día si tienes alguna actividad nueva por registrar.",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 12))

        self.rem_enabled_var = ctk.BooleanVar(
            value=str(settings.get("reminders_enabled", "1")).strip() in {"1", "true", "True"}
        )
        ctk.CTkSwitch(
            card,
            text="Activar notificaciones diarias",
            variable=self.rem_enabled_var,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._update_reminder_preview,
        ).pack(anchor="w", padx=18, pady=(0, 14))

        grid_box = ctk.CTkFrame(card, fg_color="transparent")
        grid_box.pack(fill="x", padx=18, pady=(0, 10))
        grid_box.grid_columnconfigure(0, weight=1)
        grid_box.grid_columnconfigure(1, weight=1)
        grid_box.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(
            grid_box, text="Veces al día", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=(0, 4))
        ctk.CTkLabel(
            grid_box, text="Hora inicio (HH:MM)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=0, column=1, sticky="ew", padx=4, pady=(0, 4))
        ctk.CTkLabel(
            grid_box, text="Hora fin (HH:MM)", font=ctk.CTkFont(size=12, weight="bold"), anchor="w"
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0), pady=(0, 4))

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

    def _save_general_settings(self) -> None:
        theme_mode = "Dark" if self.theme_menu.get() == "Oscuro" else "Light"
        updates = {
            "org_name": self._setting_entries["org_name"].get().strip(),
            "author_name": self._setting_entries["author_name"].get().strip() or "Abel Daza",
            "author_role": self._setting_entries["author_role"].get().strip(),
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
    # Tab 2: Carpetas y Proyectos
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
                    ctk.CTkLabel(
                        prow,
                        text=f"↳ {proj['name']} ({proj['activity_count']} actividades)",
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
    # Tab 3: Categorías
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
            self.tab_categories,
            fg_color=COLORS["bg_card"],
            corner_radius=10,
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
    # Tab 4: Respaldo y Restauración de BD
    # ------------------------------------------------------------------
    def _build_backup_tab(self) -> None:
        card = ctk.CTkFrame(self.tab_backup, fg_color=COLORS["bg_card"], corner_radius=10)
        card.pack(fill="both", expand=True, padx=8, pady=8)

        ctk.CTkLabel(
            card,
            text="Ubicación actual de la base de datos SQLite",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(18, 4))

        path_box = ctk.CTkEntry(card, height=36, corner_radius=8)
        path_box.insert(0, str(self.db.db_path))
        path_box.configure(state="readonly")
        path_box.pack(fill="x", padx=18, pady=(0, 8))

        ctk.CTkButton(
            card,
            text="Abrir carpeta de datos",
            width=180,
            height=34,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=lambda: open_evidence(str(self.db.db_path.parent)),
        ).pack(anchor="w", padx=18, pady=(0, 18))

        ctk.CTkFrame(card, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=18, pady=6)

        ctk.CTkLabel(
            card,
            text="Copia de seguridad y restauración manual",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(12, 4))

        ctk.CTkLabel(
            card,
            text=(
                "Exporta una copia completa de tus carpetas, proyectos, categorías y actividades.\n"
                "Al restaurar un respaldo, se guarda automáticamente una copia preventiva (.pre_restore.bak)."
            ),
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 16))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=4)

        ctk.CTkButton(
            btn_row,
            text="💾  Crear respaldo (.db)",
            height=40,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._backup_db,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="♻  Restaurar respaldo (.db)",
            height=40,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._restore_db,
        ).pack(side="left", padx=(12, 0))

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
