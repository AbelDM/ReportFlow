"""Modal para crear, editar o duplicar registros de actividades."""

from __future__ import annotations

from tkinter import filedialog, messagebox
from typing import Any, Callable

import customtkinter as ctk

from database.db_manager import DatabaseError, DatabaseManager
from ui.theme import COLORS, DatePickerField, center_window
from utils.helpers import (
    apply_window_icon,
    open_evidence,
    today_iso,
    validate_evidence_link,
)


class ActivityModal(ctk.CTkToplevel):
    """Formulario modal de actividad con validaciones y soporte de evidencias."""

    def __init__(
        self,
        parent: ctk.CTk,
        db: DatabaseManager,
        *,
        mode: str = "create",
        activity: dict[str, Any] | None = None,
        default_folder_id: int | None = None,
        default_project_id: int | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.mode = mode  # "create" | "edit" | "duplicate"
        self.activity = activity
        self.on_saved = on_saved

        titles = {
            "create": "Nueva Actividad",
            "edit": "Editar Actividad",
            "duplicate": "Duplicar Actividad",
        }
        self.title(f"{titles.get(mode, 'Actividad')} — ReportFlow")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        self._folders = self.db.list_folders()
        self._categories = self.db.list_categories()
        self._folder_map: dict[str, int] = {f["name"]: int(f["id"]) for f in self._folders}
        self._project_map: dict[str, int] = {}
        self._category_map: dict[str, int] = {c["name"]: int(c["id"]) for c in self._categories}

        self._build_ui(default_folder_id, default_project_id)
        center_window(self, 650, 620, parent)
        self.grab_set()
        self.focus_force()

    def _build_ui(
        self,
        default_folder_id: int | None,
        default_project_id: int | None,
    ) -> None:
        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=58)
        header.pack(fill="x")
        header.pack_propagate(False)

        subtitle_map = {
            "create": "Registra una nueva actividad en un proyecto",
            "edit": "Modifica los detalles de la actividad seleccionada",
            "duplicate": "Revisa o ajusta los datos para crear una copia rápida",
        }
        ctk.CTkLabel(
            header,
            text=subtitle_map.get(self.mode, ""),
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left", padx=20)

        form = ctk.CTkScrollableFrame(wrapper, fg_color=COLORS["bg_card"], corner_radius=12)
        form.pack(fill="both", expand=True, padx=16, pady=14)
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)

        # 1. Título (obligatorio)
        ctk.CTkLabel(
            form,
            text="Título de la actividad *",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 4))

        self.title_entry = ctk.CTkEntry(
            form,
            placeholder_text="Ej. Diseño de pieza gráfica para campaña institucional",
            height=36,
            corner_radius=8,
        )
        self.title_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        # 2. Carpeta y Proyecto (obligatorio)
        ctk.CTkLabel(
            form,
            text="Carpeta *",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=(12, 6), pady=(2, 4))

        ctk.CTkLabel(
            form,
            text="Proyecto *",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=2, column=1, sticky="ew", padx=(6, 12), pady=(2, 4))

        folder_names = list(self._folder_map.keys()) or ["(Sin carpetas)"]
        self.folder_menu = ctk.CTkOptionMenu(
            form,
            values=folder_names,
            height=36,
            corner_radius=8,
            command=self._on_folder_changed,
        )
        self.folder_menu.grid(row=3, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))

        self.project_menu = ctk.CTkOptionMenu(
            form,
            values=["(Sin proyectos)"],
            height=36,
            corner_radius=8,
        )
        self.project_menu.grid(row=3, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))

        # 3. Categoría y Fecha (ambos obligatorios)
        ctk.CTkLabel(
            form,
            text="Categoría / Tipo de actividad *",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=4, column=0, sticky="ew", padx=(12, 6), pady=(2, 4))

        ctk.CTkLabel(
            form,
            text="Fecha (DD/MM/YYYY) *",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=4, column=1, sticky="ew", padx=(6, 12), pady=(2, 4))

        cat_names = list(self._category_map.keys()) or ["(Sin categorías)"]
        self.category_menu = ctk.CTkOptionMenu(
            form,
            values=cat_names,
            height=36,
            corner_radius=8,
        )
        self.category_menu.grid(row=5, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))

        initial_date = (
            self.activity["activity_date"]
            if self.activity and self.activity.get("activity_date")
            else today_iso()
        )
        self.date_picker = DatePickerField(form, initial_iso=initial_date, width=220)
        self.date_picker.grid(row=5, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))

        # 4. Indicador
        ctk.CTkLabel(
            form,
            text="Indicador (según proyecto)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=6, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))

        self.indicator_entry = ctk.CTkEntry(
            form,
            placeholder_text="Ej. IND-02 / Meta mensual de publicaciones",
            height=36,
            corner_radius=8,
        )
        self.indicator_entry.grid(row=7, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        # 5. Enlace de evidencia + Examinar + Probar
        ctk.CTkLabel(
            form,
            text="Enlace de evidencia (URL web o ruta local a archivo/carpeta)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=8, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))

        evidence_row = ctk.CTkFrame(form, fg_color="transparent")
        evidence_row.grid(row=9, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))

        self.evidence_entry = ctk.CTkEntry(
            evidence_row,
            placeholder_text="https://drive.google.com/... o C:\\Ruta\\archivo.pdf",
            height=36,
            corner_radius=8,
        )
        self.evidence_entry.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            evidence_row,
            text="Examinar",
            width=84,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._browse_file,
        ).pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            evidence_row,
            text="Probar enlace",
            width=102,
            height=36,
            corner_radius=8,
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=self._test_evidence,
        ).pack(side="left", padx=(6, 0))

        # 6. Observaciones / Notas
        ctk.CTkLabel(
            form,
            text="Descripción u observaciones (opcional)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).grid(row=10, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))

        self.notes_box = ctk.CTkTextbox(form, height=96, corner_radius=8, border_width=1)
        self.notes_box.grid(row=11, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12))

        # Botonera inferior
        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            footer,
            text="Cancelar",
            width=110,
            height=38,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        save_label = "Guardar cambios" if self.mode == "edit" else "Guardar actividad"
        ctk.CTkButton(
            footer,
            text=save_label,
            width=150,
            height=38,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._save,
        ).pack(side="right")

        self._populate_initial_values(default_folder_id, default_project_id)

    def _populate_initial_values(
        self,
        default_folder_id: int | None,
        default_project_id: int | None,
    ) -> None:
        target_folder_id = default_folder_id
        target_project_id = default_project_id

        if self.activity:
            self.title_entry.insert(0, self.activity.get("title", ""))
            self.indicator_entry.insert(0, self.activity.get("indicator", ""))
            self.evidence_entry.insert(0, self.activity.get("evidence_link", ""))
            notes = self.activity.get("notes", "")
            if notes:
                self.notes_box.insert("1.0", notes)

            cat_name = self.activity.get("category_name")
            if cat_name and cat_name in self._category_map:
                self.category_menu.set(cat_name)

            target_folder_id = self.activity.get("folder_id")
            target_project_id = self.activity.get("project_id")

        if self._folders:
            selected_folder_name = self._folders[0]["name"]
            if target_folder_id is not None:
                for f in self._folders:
                    if int(f["id"]) == int(target_folder_id):
                        selected_folder_name = f["name"]
                        break
            self.folder_menu.set(selected_folder_name)
            self._on_folder_changed(selected_folder_name, select_project_id=target_project_id)

    def _on_folder_changed(
        self, folder_name: str, select_project_id: int | None = None
    ) -> None:
        folder_id = self._folder_map.get(folder_name)
        if folder_id is None:
            self._project_map = {}
            self.project_menu.configure(values=["(Sin proyectos)"])
            self.project_menu.set("(Sin proyectos)")
            return

        projects = self.db.list_projects(folder_id=folder_id)
        self._project_map = {p["name"]: int(p["id"]) for p in projects}
        if not projects:
            self.project_menu.configure(values=["(Sin proyectos en esta carpeta)"])
            self.project_menu.set("(Sin proyectos en esta carpeta)")
            return

        names = list(self._project_map.keys())
        self.project_menu.configure(values=names)
        selected_name = names[0]
        if select_project_id is not None:
            for p in projects:
                if int(p["id"]) == int(select_project_id):
                    selected_name = p["name"]
                    break
        self.project_menu.set(selected_name)

    def _browse_file(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title="Seleccionar archivo de evidencia",
        )
        if selected:
            self.evidence_entry.delete(0, "end")
            self.evidence_entry.insert(0, selected)

    def _test_evidence(self) -> None:
        raw = self.evidence_entry.get().strip()
        if not raw:
            messagebox.showinfo(
                "Sin evidencia",
                "Ingresa una URL o selecciona un archivo local para probar el enlace.",
                parent=self,
            )
            return
        ok, msg = open_evidence(raw)
        if not ok:
            messagebox.showwarning("No se pudo abrir la evidencia", msg, parent=self)

    def _save(self) -> None:
        title = self.title_entry.get().strip()
        if not title:
            messagebox.showwarning(
                "Campo obligatorio",
                "El título de la actividad es obligatorio.",
                parent=self,
            )
            self.title_entry.focus_set()
            return

        project_id = self._project_map.get(self.project_menu.get())
        if not project_id:
            messagebox.showwarning(
                "Proyecto requerido",
                "Debes seleccionar un proyecto válido. Si la carpeta no tiene proyectos, crea uno primero.",
                parent=self,
            )
            return

        category_id = self._category_map.get(self.category_menu.get())
        if not category_id:
            messagebox.showwarning(
                "Categoría requerida",
                "Debes seleccionar una categoría válida.",
                parent=self,
            )
            return

        try:
            iso_date = self.date_picker.get_iso()
        except ValueError as exc:
            messagebox.showwarning("Fecha inválida", str(exc), parent=self)
            return

        evidence = self.evidence_entry.get().strip()
        valid_ev, ev_msg = validate_evidence_link(evidence)
        if not valid_ev:
            messagebox.showwarning("Enlace de evidencia inválido", ev_msg, parent=self)
            return

        indicator = self.indicator_entry.get().strip()
        notes = self.notes_box.get("1.0", "end").strip()

        try:
            if self.mode == "edit" and self.activity:
                self.db.update_activity(
                    int(self.activity["id"]),
                    project_id=project_id,
                    title=title,
                    category_id=category_id,
                    activity_date=iso_date,
                    evidence_link=evidence,
                    indicator=indicator,
                    notes=notes,
                )
            else:
                self.db.create_activity(
                    project_id=project_id,
                    title=title,
                    category_id=category_id,
                    activity_date=iso_date,
                    evidence_link=evidence,
                    indicator=indicator,
                    notes=notes,
                )
        except DatabaseError as exc:
            messagebox.showerror("Error al guardar", str(exc), parent=self)
            return

        if self.on_saved:
            self.on_saved()
        self.destroy()
