"""Modal de cuenta de usuario en la nube (Supabase Auth), sincronización e informes compartidos."""

from __future__ import annotations

import threading
from tkinter import filedialog, messagebox
from typing import Any, Callable

import customtkinter as ctk

from database.db_manager import DatabaseManager
from ui.theme import COLORS, center_window
from utils.cloud_auth_sync import CloudAuthError, SupabaseCloudClient
from utils.helpers import APP_NAME, apply_window_icon, open_evidence, truncate_text


class CloudAccountModal(ctk.CTkToplevel):
    """Permite iniciar sesión / registrarse, sincronizar con el móvil y ver informes en la nube."""

    def __init__(
        self,
        parent: ctk.CTk,
        db: DatabaseManager,
        cloud: SupabaseCloudClient,
        *,
        on_synced: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.cloud = cloud
        self.on_synced = on_synced

        self.title(f"Cuenta y Sincronización en la Nube — {APP_NAME}")
        self.resizable(True, True)
        self.minsize(640, 520)
        self.transient(parent)
        apply_window_icon(self)

        self.wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        self.wrapper.pack(fill="both", expand=True)

        self._render_view()
        center_window(self, 700, 580, parent)
        self.grab_set()
        self.focus_force()

    def _clear_wrapper(self) -> None:
        for child in self.wrapper.winfo_children():
            child.destroy()

    def _render_view(self) -> None:
        self._clear_wrapper()
        if self.cloud.is_authenticated:
            self._build_authenticated_view()
        else:
            self._build_login_view()

    # ------------------------------------------------------------------
    # Vista: Iniciar sesión / Crear cuenta
    # ------------------------------------------------------------------
    def _build_login_view(self) -> None:
        header = ctk.CTkFrame(self.wrapper, fg_color=COLORS["navy"], corner_radius=0, height=74)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(
            header,
            text="☁  Cuenta de usuario — ReportFlow Sync",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=22, pady=(14, 2))
        ctk.CTkLabel(
            header,
            text="Sincroniza automáticamente actividades e informes Word, PDF y Excel con tu celular",
            font=ctk.CTkFont(size=11),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x", padx=22)

        card = ctk.CTkFrame(
            self.wrapper,
            fg_color=COLORS["bg_card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            card,
            text="Correo electrónico",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=24, pady=(24, 4))

        self.email_entry = ctk.CTkEntry(
            card,
            placeholder_text="tu-correo@ejemplo.com",
            height=38,
            corner_radius=8,
        )
        self.email_entry.pack(fill="x", padx=24, pady=(0, 12))

        ctk.CTkLabel(
            card,
            text="Contraseña (mínimo 6 caracteres)",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=24, pady=(2, 4))

        self.pass_entry = ctk.CTkEntry(
            card,
            placeholder_text="••••••••",
            show="•",
            height=38,
            corner_radius=8,
        )
        self.pass_entry.pack(fill="x", padx=24, pady=(0, 16))
        self.pass_entry.bind("<Return>", lambda _e: self._do_login())

        self.auth_status = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            wraplength=540,
            anchor="w",
        )
        self.auth_status.pack(fill="x", padx=24, pady=(0, 12))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=24, pady=(4, 18))

        self.login_btn = ctk.CTkButton(
            btns,
            text="Iniciar sesión",
            width=155,
            height=40,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._do_login,
        )
        self.login_btn.pack(side="left")

        self.signup_btn = ctk.CTkButton(
            btns,
            text="Crear cuenta nueva",
            width=165,
            height=40,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=self._do_signup,
        )
        self.signup_btn.pack(side="left", padx=(10, 0))

        ctk.CTkLabel(
            card,
            text="Tus datos e informes están aislados por usuario con Row Level Security (RLS) y almacenamiento privado.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=24, pady=(8, 16))

    def _do_login(self) -> None:
        email = self.email_entry.get().strip()
        password = self.pass_entry.get()
        self.auth_status.configure(text="Conectando...", text_color=COLORS["sky"])
        self.login_btn.configure(state="disabled")
        self.signup_btn.configure(state="disabled")

        def _worker() -> None:
            try:
                self.cloud.sign_in(email, password)
                self.cloud.sync_database(self.db)
                self.after(0, self._after_auth_success)
            except Exception as exc:
                self.after(0, lambda: self._show_auth_error(str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _do_signup(self) -> None:
        email = self.email_entry.get().strip()
        password = self.pass_entry.get()
        self.auth_status.configure(text="Creando cuenta...", text_color=COLORS["sky"])
        self.login_btn.configure(state="disabled")
        self.signup_btn.configure(state="disabled")

        def _worker() -> None:
            try:
                signed_in, msg = self.cloud.sign_up(email, password)
                if signed_in:
                    self.cloud.sync_database(self.db)
                    self.after(0, self._after_auth_success)
                else:
                    self.after(0, lambda: self._show_auth_info(msg))
            except Exception as exc:
                self.after(0, lambda: self._show_auth_error(str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _after_auth_success(self) -> None:
        if not self.winfo_exists():
            return
        if self.on_synced:
            self.on_synced()
        self._render_view()

    def _show_auth_error(self, msg: str) -> None:
        if not self.winfo_exists():
            return
        self.login_btn.configure(state="normal")
        self.signup_btn.configure(state="normal")
        self.auth_status.configure(text=msg, text_color=COLORS["danger"])

    def _show_auth_info(self, msg: str) -> None:
        if not self.winfo_exists():
            return
        self.login_btn.configure(state="normal")
        self.signup_btn.configure(state="normal")
        self.auth_status.configure(text=msg, text_color=COLORS["success"])

    # ------------------------------------------------------------------
    # Vista: Usuario conectado + Sincronización + Mis informes en la nube
    # ------------------------------------------------------------------
    def _build_authenticated_view(self) -> None:
        header = ctk.CTkFrame(self.wrapper, fg_color=COLORS["navy"], corner_radius=0, height=74)
        header.pack(fill="x")
        header.pack_propagate(False)

        h_inner = ctk.CTkFrame(header, fg_color="transparent")
        h_inner.pack(fill="both", expand=True, padx=18, pady=12)

        left = ctk.CTkFrame(h_inner, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            left,
            text=f"☁  Conectado: {self.cloud.user_email}",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            left,
            text="Sincronización automática activa entre Desktop y ReportFlow Mobile",
            font=ctk.CTkFont(size=11),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x")

        ctk.CTkButton(
            h_inner,
            text="Cerrar sesión",
            width=112,
            height=32,
            corner_radius=8,
            fg_color="#2A4D7C",
            hover_color=COLORS["danger"],
            text_color="#FFFFFF",
            command=self._logout,
        ).pack(side="right", pady=6)

        bar = ctk.CTkFrame(self.wrapper, fg_color="transparent")
        bar.pack(fill="x", padx=16, pady=(12, 8))

        self.sync_btn = ctk.CTkButton(
            bar,
            text="🔄  Sincronizar ahora (Desktop ↔ Móvil)",
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._sync_now,
        )
        self.sync_btn.pack(side="left")

        self.sync_status_lbl = ctk.CTkLabel(
            bar,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
        )
        self.sync_status_lbl.pack(side="left", padx=12)

        ctk.CTkLabel(
            self.wrapper,
            text="MIS INFORMES EN LA NUBE (DISPONIBLES TAMBIÉN EN EL MÓVIL)",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(6, 4))

        self.reports_scroll = ctk.CTkScrollableFrame(
            self.wrapper, fg_color=COLORS["bg_card"], corner_radius=12
        )
        self.reports_scroll.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        footer = ctk.CTkFrame(self.wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(
            footer,
            text="Cerrar",
            width=100,
            height=34,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right")

        self._load_reports_async()

    def _sync_now(self) -> None:
        self.sync_btn.configure(state="disabled", text="Sincronizando...")
        self.sync_status_lbl.configure(text="")

        def _worker() -> None:
            try:
                stats = self.cloud.sync_database(self.db)
                self.after(0, lambda: self._on_sync_done(stats))
            except Exception as exc:
                self.after(0, lambda: self._on_sync_err(str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_sync_done(self, stats: dict[str, int]) -> None:
        if not self.winfo_exists():
            return
        self.sync_btn.configure(state="normal", text="🔄  Sincronizar ahora (Desktop ↔ Móvil)")
        self.sync_status_lbl.configure(
            text=f"✓ Sincronizado (+{stats['activities_added']} nuevas, {stats['activities_updated']} act.)",
            text_color=COLORS["success"],
        )
        if self.on_synced:
            self.on_synced()
        self._load_reports_async()

    def _on_sync_err(self, msg: str) -> None:
        if not self.winfo_exists():
            return
        self.sync_btn.configure(state="normal", text="🔄  Sincronizar ahora (Desktop ↔ Móvil)")
        self.sync_status_lbl.configure(text=msg, text_color=COLORS["danger"])

    def _load_reports_async(self) -> None:
        for child in self.reports_scroll.winfo_children():
            child.destroy()
        ctk.CTkLabel(
            self.reports_scroll,
            text="Cargando informes de tu cuenta...",
            text_color=COLORS["text_muted"],
        ).pack(pady=24)

        def _worker() -> None:
            try:
                reports = self.cloud.list_cloud_reports()
                self.after(0, lambda: self._render_reports(reports))
            except Exception as exc:
                self.after(0, lambda: self._render_reports_error(str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _render_reports_error(self, msg: str) -> None:
        if not self.winfo_exists():
            return
        for child in self.reports_scroll.winfo_children():
            child.destroy()
        ctk.CTkLabel(self.reports_scroll, text=msg, text_color=COLORS["danger"]).pack(pady=20)

    def _render_reports(self, reports: list[dict[str, Any]]) -> None:
        if not self.winfo_exists():
            return
        for child in self.reports_scroll.winfo_children():
            child.destroy()

        if not reports:
            ctk.CTkLabel(
                self.reports_scroll,
                text="Aún no hay informes subidos a tu cuenta.\nCada informe Word, PDF o Excel que generes aparecerá aquí y en tu celular.",
                text_color=COLORS["text_muted"],
                justify="center",
            ).pack(pady=30)
            return

        for idx, rep in enumerate(reports):
            row = ctk.CTkFrame(
                self.reports_scroll,
                fg_color=COLORS["bg_card_alt"] if idx % 2 else COLORS["bg_card"],
                corner_radius=8,
                border_width=1,
                border_color=COLORS["border"],
            )
            row.pack(fill="x", padx=6, pady=3)

            fmt = str(rep.get("file_format", "")).upper()
            badge_color = COLORS["danger"] if fmt == "PDF" else (COLORS["success"] if fmt == "XLSX" else COLORS["navy"])
            ctk.CTkLabel(
                row,
                text=fmt,
                width=52,
                height=26,
                corner_radius=6,
                font=ctk.CTkFont(size=10, weight="bold"),
                fg_color=badge_color,
                text_color="#FFFFFF",
            ).pack(side="left", padx=(10, 8), pady=10)

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, pady=6)
            ctk.CTkLabel(
                info,
                text=truncate_text(rep.get("report_title") or rep.get("file_name", ""), 48),
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["text_primary"],
                anchor="w",
            ).pack(fill="x")
            sub_parts = [
                rep.get("project_name", ""),
                f"{rep.get('reported_months', '')} {rep.get('report_year', '')}".strip(),
                str(rep.get("created_at", ""))[:10],
            ]
            ctk.CTkLabel(
                info,
                text=" · ".join(p for p in sub_parts if p),
                font=ctk.CTkFont(size=10),
                text_color=COLORS["text_muted"],
                anchor="w",
            ).pack(fill="x")

            ctk.CTkButton(
                row,
                text="✕",
                width=30,
                height=28,
                corner_radius=6,
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["danger"],
                command=lambda _r=rep: self._delete_report(_r),
            ).pack(side="right", padx=(4, 8))

            ctk.CTkButton(
                row,
                text="Descargar",
                width=84,
                height=28,
                corner_radius=6,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLORS["sky_soft"],
                hover_color=COLORS["bg_active"],
                text_color=COLORS["sky"],
                command=lambda _r=rep: self._download_report(_r),
            ).pack(side="right", padx=2)

    def _download_report(self, rep: dict[str, Any]) -> None:
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Guardar informe descargado",
            initialfile=rep.get("file_name", "informe.pdf"),
        )
        if not dest:
            return
        try:
            saved = self.cloud.download_cloud_report(rep["storage_path"], dest)
            if messagebox.askyesno(
                "Informe descargado",
                f"Guardado en:\n{saved}\n\n¿Deseas abrirlo ahora?",
                parent=self,
            ):
                open_evidence(str(saved))
        except CloudAuthError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def _delete_report(self, rep: dict[str, Any]) -> None:
        if not messagebox.askyesno(
            "Eliminar informe en la nube",
            f"¿Eliminar «{rep.get('file_name')}» de tu cuenta en la nube?",
            parent=self,
        ):
            return
        try:
            self.cloud.delete_cloud_report(rep["id"], rep["storage_path"])
            self._load_reports_async()
        except CloudAuthError as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def _logout(self) -> None:
        self.cloud.sign_out()
        if self.on_synced:
            self.on_synced()
        self._render_view()
