"""Panel lateral izquierdo (Sidebar) moderno con edición rápida de carpetas y proyectos."""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk
from PIL import Image

from ui.theme import COLORS
from utils.helpers import APP_NAME, APP_VERSION, get_logo_png_path, truncate_text


class Sidebar(ctk.CTkFrame):
    """Barra lateral moderna con logo, árbol editable inline, ayuda, autor y tema."""

    def __init__(
        self,
        master,
        *,
        on_select_all: Callable[[], None],
        on_select_folder: Callable[[int], None],
        on_select_project: Callable[[int, int], None],
        on_new_folder: Callable[[], None],
        on_new_project: Callable[[int | None], None],
        on_edit_folder: Callable[[dict[str, Any]], None],
        on_delete_folder: Callable[[dict[str, Any]], None],
        on_edit_project: Callable[[dict[str, Any]], None],
        on_delete_project: Callable[[dict[str, Any]], None],
        on_manage_categories: Callable[[], None],
        on_open_reminders: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_open_guide: Callable[[], None],
        on_open_author: Callable[[], None],
        on_open_cloud_account: Callable[[], None],
        on_toggle_theme: Callable[[str], None],
        initial_theme: str = "Light",
    ) -> None:
        super().__init__(
            master,
            width=302,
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
        self._on_new_project = on_new_project
        self._on_edit_folder = on_edit_folder
        self._on_delete_folder = on_delete_folder
        self._on_edit_project = on_edit_project
        self._on_delete_project = on_delete_project
        self._on_toggle_theme = on_toggle_theme

        self._expanded_folders: set[int] = set()
        self._logo_image: ctk.CTkImage | None = None

        self._build_header()
        self._build_primary_nav(on_new_folder=on_new_folder)
        self._build_folder_tree()
        self._build_tools_section(
            on_manage_categories=on_manage_categories,
            on_open_reminders=on_open_reminders,
            on_open_settings=on_open_settings,
            on_open_guide=on_open_guide,
            on_open_author=on_open_author,
            on_open_cloud_account=on_open_cloud_account,
        )
        self._build_footer(initial_theme)

    def _build_header(self) -> None:
        brand = ctk.CTkFrame(self, fg_color=COLORS["navy"], corner_radius=0, height=74)
        brand.pack(fill="x")
        brand.pack_propagate(False)

        inner = ctk.CTkFrame(brand, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        logo_path = get_logo_png_path()
        if logo_path.exists():
            try:
                pil_img = Image.open(logo_path)
                self._logo_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(40, 40))
                ctk.CTkLabel(inner, image=self._logo_image, text="").pack(side="left", padx=(0, 10))
            except Exception:
                pass

        title_box = ctk.CTkFrame(inner, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)

        top_row = ctk.CTkFrame(title_box, fg_color="transparent")
        top_row.pack(fill="x")
        ctk.CTkLabel(
            top_row,
            text=APP_NAME,
            font=ctk.CTkFont(size=19, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            top_row,
            text=f"v{APP_VERSION}",
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color="#2A4D7C",
            text_color="#BAE6FD",
            corner_radius=6,
            padx=6,
            pady=1,
        ).pack(side="left", padx=(8, 0))

        ctk.CTkLabel(
            title_box,
            text="Actividades e Informes",
            font=ctk.CTkFont(size=11),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x")

    def _build_primary_nav(self, *, on_new_folder: Callable[[], None]) -> None:
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", padx=12, pady=(12, 8))

        self.all_btn = ctk.CTkButton(
            nav,
            text="Todas las actividades",
            anchor="w",
            height=38,
            corner_radius=10,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["bg_active"],
            hover_color=COLORS["bg_hover"],
            text_color=COLORS["text_primary"],
            command=self._on_select_all,
        )
        self.all_btn.pack(fill="x", pady=(0, 8))

        quick_create = ctk.CTkFrame(nav, fg_color="transparent")
        quick_create.pack(fill="x")
        quick_create.grid_columnconfigure(0, weight=1)
        quick_create.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            quick_create,
            text="+ Carpeta",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=on_new_folder,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ctk.CTkButton(
            quick_create,
            text="+ Proyecto",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=lambda: self._on_new_project(None),
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

    def _build_folder_tree(self) -> None:
        lbl_row = ctk.CTkFrame(self, fg_color="transparent")
        lbl_row.pack(fill="x", padx=14, pady=(4, 2))
        ctk.CTkLabel(
            lbl_row,
            text="CARPETAS Y PROYECTOS",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            lbl_row,
            text="✎ editar rápido",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["text_muted"],
        ).pack(side="right")

        self.tree_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
        )
        self.tree_scroll.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    def _build_tools_section(
        self,
        *,
        on_manage_categories: Callable[[], None],
        on_open_reminders: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_open_guide: Callable[[], None],
        on_open_author: Callable[[], None],
        on_open_cloud_account: Callable[[], None],
    ) -> None:
        ctk.CTkFrame(self, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=14, pady=(4, 6))

        actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        actions_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.cloud_btn = ctk.CTkButton(
            actions_frame,
            text="Cuenta y Sincronización",
            anchor="w",
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=on_open_cloud_account,
        )
        self.cloud_btn.pack(fill="x", pady=(0, 6))

        specs = [
            ("Categorías", on_manage_categories),
            ("Recordatorios diarios", on_open_reminders),
            ("Configuración y Respaldo", on_open_settings),
            ("Guía de uso", on_open_guide),
            ("Autor del programa", on_open_author),
        ]
        for label, cmd in specs:
            ctk.CTkButton(
                actions_frame,
                text=label,
                anchor="w",
                height=30,
                corner_radius=8,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_primary"],
                command=cmd,
            ).pack(fill="x", pady=1)

    def set_cloud_status(self, email: str) -> None:
        if email:
            self.cloud_btn.configure(text=f"●  {truncate_text(email, 24)}")
        else:
            self.cloud_btn.configure(text="Iniciar sesión (Sync)")

    def _build_footer(self, initial_theme: str) -> None:
        ctk.CTkFrame(self, height=1, fg_color=COLORS["border"]).pack(fill="x", padx=14, pady=(4, 8))

        theme_row = ctk.CTkFrame(self, fg_color="transparent")
        theme_row.pack(fill="x", padx=14, pady=(0, 12))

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
        """Renderiza el árbol de carpetas y proyectos con controles rápidos de edición."""
        all_active = active_folder_id is None and active_project_id is None
        self.all_btn.configure(
            text=f"Todas las actividades ({total_activities})",
            fg_color=COLORS["bg_active"] if all_active else "transparent",
        )

        if active_folder_id is not None:
            self._expanded_folders.add(active_folder_id)
        elif not self._expanded_folders and folders:
            for f in folders[:3]:
                self._expanded_folders.add(int(f["id"]))

        for child in self.tree_scroll.winfo_children():
            child.destroy()

        if not folders:
            ctk.CTkLabel(
                self.tree_scroll,
                text="Sin carpetas todavía.\nPulsa «+ Carpeta» arriba para\nempezar a organizar.",
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_muted"],
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=10, pady=12)
            return

        for folder in folders:
            fid = int(folder["id"])
            folder_projects = projects_by_folder.get(fid, [])
            is_expanded = fid in self._expanded_folders
            is_folder_active = active_folder_id == fid and active_project_id is None

            row = ctk.CTkFrame(
                self.tree_scroll,
                fg_color=COLORS["bg_active"] if is_folder_active else "transparent",
                corner_radius=8,
            )
            row.pack(fill="x", pady=1)

            arrow = ("▾" if is_expanded else "▸") if folder_projects else "•"
            ctk.CTkButton(
                row,
                text=arrow,
                width=20,
                height=28,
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
            ).pack(side="left", padx=(2, 0))

            folder_label = f"{truncate_text(folder['name'], 16)} ({folder['activity_count']})"
            ctk.CTkButton(
                row,
                text=folder_label,
                anchor="w",
                height=30,
                corner_radius=6,
                font=ctk.CTkFont(size=12, weight="bold" if is_folder_active else "normal"),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_primary"],
                command=lambda _fid=fid: self._on_select_folder(_fid),
            ).pack(side="left", fill="x", expand=True)

            # Botones rápidos de carpeta: + proyecto, editar, eliminar
            ctk.CTkButton(
                row,
                text="✕",
                width=26,
                height=26,
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["danger"],
                command=lambda _f=folder: self._on_delete_folder(_f),
            ).pack(side="right", padx=(1, 3))

            ctk.CTkButton(
                row,
                text="✎",
                width=26,
                height=26,
                corner_radius=6,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_secondary"],
                command=lambda _f=folder: self._on_edit_folder(_f),
            ).pack(side="right", padx=1)

            ctk.CTkButton(
                row,
                text="+",
                width=26,
                height=26,
                corner_radius=6,
                font=ctk.CTkFont(size=13, weight="bold"),
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["sky"],
                command=lambda _fid=fid: self._on_new_project(_fid),
            ).pack(side="right", padx=1)

            if is_expanded and folder_projects:
                for proj in folder_projects:
                    pid = int(proj["id"])
                    is_proj_active = active_project_id == pid

                    prow = ctk.CTkFrame(
                        self.tree_scroll,
                        fg_color=COLORS["bg_active"] if is_proj_active else "transparent",
                        corner_radius=8,
                    )
                    prow.pack(fill="x", padx=(18, 2), pady=1)

                    short_proj = (proj.get("slug") or "").strip() or proj["name"]
                    ctk.CTkButton(
                        prow,
                        text=f"↳ {truncate_text(short_proj, 17)} ({proj['activity_count']})",
                        anchor="w",
                        height=28,
                        corner_radius=6,
                        font=ctk.CTkFont(size=11, weight="bold" if is_proj_active else "normal"),
                        fg_color="transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["sky"] if is_proj_active else COLORS["text_secondary"],
                        command=lambda _fid=fid, _pid=pid: self._on_select_project(_fid, _pid),
                    ).pack(side="left", fill="x", expand=True)

                    ctk.CTkButton(
                        prow,
                        text="✕",
                        width=24,
                        height=24,
                        corner_radius=6,
                        font=ctk.CTkFont(size=10, weight="bold"),
                        fg_color="transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["danger"],
                        command=lambda _p=proj: self._on_delete_project(_p),
                    ).pack(side="right", padx=(1, 3))

                    ctk.CTkButton(
                        prow,
                        text="✎",
                        width=24,
                        height=24,
                        corner_radius=6,
                        font=ctk.CTkFont(size=11),
                        fg_color="transparent",
                        hover_color=COLORS["bg_hover"],
                        text_color=COLORS["text_secondary"],
                        command=lambda _p=proj: self._on_edit_project(_p),
                    ).pack(side="right", padx=1)
