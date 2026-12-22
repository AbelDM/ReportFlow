"""Panel lateral izquierdo (Sidebar) de navegación por carpetas y proyectos."""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk
from PIL import Image

from ui.theme import COLORS
from utils.helpers import APP_AUTHOR, APP_NAME, APP_VERSION, get_logo_png_path


class Sidebar(ctk.CTkFrame):
    """Barra lateral con logo, árbol de carpetas/proyectos, accesos rápidos y tema."""

    def __init__(
        self,
        master,
        *,
        on_select_all: Callable[[], None],
        on_select_folder: Callable[[int], None],
        on_select_project: Callable[[int, int], None],
        on_new_folder: Callable[[], None],
        on_new_project: Callable[[], None],
        on_manage_categories: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_toggle_theme: Callable[[str], None],
        initial_theme: str = "Light",
    ) -> None:
        super().__init__(
            master,
            width=265,
            corner_radius=0,
            fg_color=COLORS["bg_sidebar"],
            border_width=1,
            border_color=COLORS["border"],
        )
        self.grid_propagate(False)
        self.pack_propagate(False)

        self._on_select_all = on_select_all
        self._on_select_folder = on_select_folder
        self._on_select_project = on_select_project
        self._on_toggle_theme = on_toggle_theme

        self._expanded_folders: set[int] = set()
        self._logo_image: ctk.CTkImage | None = None

        self._build_header()
        self._build_all_activities_button()
        self._build_folder_tree()
        self._build_quick_actions(
            on_new_folder=on_new_folder,
            on_new_project=on_new_project,
            on_manage_categories=on_manage_categories,
            on_open_settings=on_open_settings,
        )
        self._build_footer(initial_theme)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(18, 12))

        logo_path = get_logo_png_path()
        if logo_path.exists():
            try:
                pil_img = Image.open(logo_path)
                self._logo_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(38, 38))
                ctk.CTkLabel(header, image=self._logo_image, text="").pack(side="left", padx=(0, 10))
            except Exception:
                pass

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            title_box,
            text=APP_NAME,
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            title_box,
            text="Gestión de Actividades e Informes",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(fill="x")

        ctk.CTkFrame(self, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=14, pady=(2, 10))

    def _build_all_activities_button(self) -> None:
        self.all_btn = ctk.CTkButton(
            self,
            text="📋  Todas las actividades",
            anchor="w",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["bg_active"],
            hover_color=COLORS["bg_hover"],
            text_color=COLORS["text_primary"],
            command=self._on_select_all,
        )
        self.all_btn.pack(fill="x", padx=12, pady=(0, 10))

    def _build_folder_tree(self) -> None:
        ctk.CTkLabel(
            self,
            text="CARPETAS Y PROYECTOS",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))

        self.tree_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self.tree_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _build_quick_actions(
        self,
        *,
        on_new_folder: Callable[[], None],
        on_new_project: Callable[[], None],
        on_manage_categories: Callable[[], None],
        on_open_settings: Callable[[], None],
    ) -> None:
        ctk.CTkFrame(self, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=14, pady=(4, 8))

        ctk.CTkLabel(
            self,
            text="ACCESOS RÁPIDOS",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 6))

        actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        actions_frame.pack(fill="x", padx=12, pady=(0, 8))

        quick_specs = [
            ("+ Nueva Carpeta", on_new_folder),
            ("+ Nuevo Proyecto", on_new_project),
            ("🏷  Gestionar Categorías", on_manage_categories),
            ("⚙  Configuración / Respaldo", on_open_settings),
        ]
        for label, cmd in quick_specs:
            ctk.CTkButton(
                actions_frame,
                text=label,
                anchor="w",
                height=32,
                corner_radius=8,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_primary"],
                command=cmd,
            ).pack(fill="x", pady=2)

    def _build_footer(self, initial_theme: str) -> None:
        ctk.CTkFrame(self, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=14, pady=(4, 10))

        theme_row = ctk.CTkFrame(self, fg_color="transparent")
        theme_row.pack(fill="x", padx=14, pady=(0, 8))

        ctk.CTkLabel(
            theme_row,
            text="Tema",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_secondary"],
        ).pack(side="left")

        current_label = "Oscuro" if initial_theme.lower() == "dark" else "Claro"
        self.theme_selector = ctk.CTkSegmentedButton(
            theme_row,
            values=["Claro", "Oscuro"],
            height=28,
            command=self._handle_theme_change,
        )
        self.theme_selector.set(current_label)
        self.theme_selector.pack(side="right")

        ctk.CTkLabel(
            self,
            text=f"{APP_AUTHOR} · v{APP_VERSION}",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["text_muted"],
        ).pack(pady=(0, 10))

    def _handle_theme_change(self, selected: str) -> None:
        mode = "Dark" if selected == "Oscuro" else "Light"
        self._on_toggle_theme(mode)

    def set_theme_ui(self, theme_mode: str) -> None:
        self.theme_selector.set("Oscuro" if theme_mode.lower() == "dark" else "Claro")

    def _toggle_folder_expand(
        self,
        folder_id: int,
        folders: list[dict[str, Any]],
        projects_by_folder: dict[int, list[dict[str, Any]]],
        active_folder_id: int | None,
        active_project_id: int | None,
        total_activities: int,
    ) -> None:
        if folder_id in self._expanded_folders:
            self._expanded_folders.remove(folder_id)
        else:
            self._expanded_folders.add(folder_id)
        self.refresh_tree(
            folders=folders,
            projects_by_folder=projects_by_folder,
            active_folder_id=active_folder_id,
            active_project_id=active_project_id,
            total_activities=total_activities,
        )

    def refresh_tree(
        self,
        *,
        folders: list[dict[str, Any]],
        projects_by_folder: dict[int, list[dict[str, Any]]],
        active_folder_id: int | None,
        active_project_id: int | None,
        total_activities: int,
    ) -> None:
        """Actualiza el árbol de carpetas/proyectos y marca el elemento activo."""
        all_active = active_folder_id is None and active_project_id is None
        self.all_btn.configure(
            text=f"📋  Todas las actividades ({total_activities})",
            fg_color=COLORS["bg_active"] if all_active else "transparent",
        )

        # Expandir automáticamente la carpeta activa si existe
        if active_folder_id is not None:
            self._expanded_folders.add(active_folder_id)
        elif not self._expanded_folders and folders:
            # Por comodidad, expandir las primeras carpetas al abrir
            for f in folders[:3]:
                self._expanded_folders.add(int(f["id"]))

        for child in self.tree_scroll.winfo_children():
            child.destroy()

        if not folders:
            ctk.CTkLabel(
                self.tree_scroll,
                text="Sin carpetas todavía.\nUsa «+ Nueva Carpeta» para\norganizar tus proyectos.",
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_muted"],
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=8, pady=12)
            return

        for folder in folders:
            fid = int(folder["id"])
            folder_projects = projects_by_folder.get(fid, [])
            is_expanded = fid in self._expanded_folders
            is_folder_active = active_folder_id == fid and active_project_id is None

            row = ctk.CTkFrame(self.tree_scroll, fg_color="transparent")
            row.pack(fill="x", pady=1)

            arrow = "▾" if is_expanded else "▸"
            if not folder_projects:
                arrow = "•"

            ctk.CTkButton(
                row,
                text=arrow,
                width=22,
                height=30,
                corner_radius=6,
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_secondary"],
                command=lambda _fid=fid: self._toggle_folder_expand(
                    _fid,
                    folders,
                    projects_by_folder,
                    active_folder_id,
                    active_project_id,
                    total_activities,
                ),
            ).pack(side="left")

            folder_label = f"📁 {folder['name']} ({folder['activity_count']})"
            ctk.CTkButton(
                row,
                text=folder_label,
                anchor="w",
                height=30,
                corner_radius=8,
                font=ctk.CTkFont(size=12, weight="bold" if is_folder_active else "normal"),
                fg_color=COLORS["bg_active"] if is_folder_active else "transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_primary"],
                command=lambda _fid=fid: self._on_select_folder(_fid),
            ).pack(side="left", fill="x", expand=True)

            if is_expanded and folder_projects:
                for proj in folder_projects:
                    pid = int(proj["id"])
                    is_proj_active = active_project_id == pid
                    ctk.CTkButton(
                        self.tree_scroll,
                        text=f"↳ {proj['name']} ({proj['activity_count']})",
                        anchor="w",
                        height=28,
                        corner_radius=8,
                        font=ctk.CTkFont(size=12, weight="bold" if is_proj_active else "normal"),
                        fg_color=COLORS["bg_active"] if is_proj_active else "transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["sky"] if is_proj_active else COLORS["text_secondary"],
                        command=lambda _fid=fid, _pid=pid: self._on_select_project(_fid, _pid),
                    ).pack(fill="x", padx=(26, 2), pady=1)
