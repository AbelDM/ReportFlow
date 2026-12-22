"""Modales de actualización desde GitHub Releases y recordatorio diario de actividades."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import webbrowser
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from ui.theme import COLORS, center_window
from utils.helpers import APP_NAME, apply_window_icon, play_notification_sound
from utils.updater import ReleaseInfo, download_installer
from utils.version import APP_VERSION


class UpdateAvailableModal(ctk.CTkToplevel):
    """Modal discreto que informa una nueva versión y permite descargar/ejecutar el instalador."""

    def __init__(
        self,
        parent: ctk.CTk | ctk.CTkToplevel,
        release: ReleaseInfo,
        *,
        on_close_app: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.release = release
        self.on_close_app = on_close_app
        self._downloading = False

        self.title(f"Actualización disponible — {APP_NAME}")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=66)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text=f"Nueva versión disponible: v{release.version}",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(12, 0))

        ctk.CTkLabel(
            header,
            text=f"Versión instalada: v{APP_VERSION}  →  Disponible: v{release.version}",
            font=ctk.CTkFont(size=11),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 8))

        body = ctk.CTkFrame(wrapper, fg_color=COLORS["bg_card"], corner_radius=12)
        body.pack(fill="both", expand=True, padx=16, pady=14)

        ctk.CTkLabel(
            body,
            text="Novedades de esta versión:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 6))

        notes_box = ctk.CTkTextbox(body, height=150, corner_radius=8, border_width=1)
        notes_box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        notes_box.insert("1.0", release.notes or "Mejoras generales y correcciones.")
        notes_box.configure(state="disabled")

        self.progress_bar = ctk.CTkProgressBar(body, height=10, corner_radius=5)
        self.progress_bar.set(0)

        self.status_label = ctk.CTkLabel(
            body,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"],
            anchor="w",
        )

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))

        self.later_btn = ctk.CTkButton(
            footer,
            text="Más tarde",
            width=110,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        )
        self.later_btn.pack(side="right", padx=(8, 0))

        action_label = "Actualizar ahora" if release.installer_url else "Ver descarga en GitHub"
        self.update_btn = ctk.CTkButton(
            footer,
            text=action_label,
            width=165,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._start_update,
        )
        self.update_btn.pack(side="right")

        center_window(self, 520, 390, parent)
        self.grab_set()
        self.focus_force()

    def _start_update(self) -> None:
        if self._downloading:
            return

        if not self.release.installer_url:
            webbrowser.open(self.release.release_url, new=2)
            self.destroy()
            return

        self._downloading = True
        self.update_btn.configure(state="disabled", text="Descargando...")
        self.later_btn.configure(state="disabled")
        self.progress_bar.pack(fill="x", padx=14, pady=(0, 4))
        self.status_label.pack(fill="x", padx=14, pady=(0, 10))
        self.status_label.configure(text="Iniciando descarga del instalador...")

        def _on_progress(downloaded: int, total: int) -> None:
            def _ui() -> None:
                if not self.winfo_exists():
                    return
                if total > 0:
                    ratio = min(1.0, downloaded / total)
                    self.progress_bar.set(ratio)
                    mb_done = downloaded / (1024 * 1024)
                    mb_tot = total / (1024 * 1024)
                    self.status_label.configure(
                        text=f"Descargando {self.release.installer_name or 'instalador'}: {mb_done:.1f} / {mb_tot:.1f} MB ({ratio * 100:.0f}%)"
                    )
                else:
                    mb_done = downloaded / (1024 * 1024)
                    self.status_label.configure(text=f"Descargando... {mb_done:.1f} MB")

            self.after(0, _ui)

        def _worker() -> None:
            try:
                exe_path = download_installer(
                    self.release.installer_url or "",
                    self.release.installer_name,
                    on_progress=_on_progress,
                )
                self.after(0, lambda: self._launch_installer(exe_path))
            except Exception as exc:
                self.after(0, lambda: self._handle_download_error(exc))

        threading.Thread(target=_worker, name="ReportFlowDownload", daemon=True).start()

    def _launch_installer(self, exe_path) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(exe_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen([str(exe_path)])
        except Exception as exc:
            self._handle_download_error(exc)
            return

        # Cierra la app actual para que el instalador pueda reemplazar los archivos
        self.destroy()
        self.on_close_app()

    def _handle_download_error(self, exc: Exception) -> None:
        self._downloading = False
        if not self.winfo_exists():
            return
        self.update_btn.configure(state="normal", text="Reintentar actualización")
        self.later_btn.configure(state="normal")
        self.status_label.configure(text="Error durante la descarga.")
        messagebox.showerror(
            "Error al actualizar",
            f"No se pudo descargar o ejecutar el instalador:\n{exc}\n\n"
            "Puedes descargarlo manualmente desde GitHub Releases.",
            parent=self,
        )


class ReminderPromptModal(ctk.CTkToplevel):
    """Notificación diaria con sonido que pregunta al usuario si tiene actividades por reportar."""

    def __init__(
        self,
        parent: ctk.CTk,
        *,
        today_count: int,
        slot_label: str,
        sound_enabled: bool = True,
        on_register_now: Callable[[], None],
        on_snooze: Callable[[int], None],
        on_skip_today: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_register_now = on_register_now
        self._on_snooze = on_snooze
        self._on_skip_today = on_skip_today

        self.title(f"Recordatorio diario — {APP_NAME}")
        self.resizable(False, False)
        self.transient(parent)
        self.attributes("-topmost", True)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=58)
        header.pack(fill="x")
        header.pack_propagate(False)

        slot_text = (
            "Recordatorio pospuesto"
            if slot_label == "pospuesto"
            else ("Notificación de prueba" if slot_label == "prueba" else f"Recordatorio de las {slot_label}")
        )
        ctk.CTkLabel(
            header,
            text=f"🔔  {slot_text}",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=18, pady=15)

        card = ctk.CTkFrame(wrapper, fg_color=COLORS["bg_card"], corner_radius=12)
        card.pack(fill="both", expand=True, padx=16, pady=14)

        if today_count == 0:
            headline = "Aún no has registrado actividades hoy"
            sub = (
                "Recuerda registrar tus actividades del día para mantener tus informes al día.\n"
                "Si no tienes actividades para hoy, puedes omitir los recordatorios por el resto del día."
            )
        elif today_count == 1:
            headline = "¿Tienes otra actividad para reportar hoy?"
            sub = "Llevas 1 actividad registrada hoy. ¿Deseas agregar otra ahora?"
        else:
            headline = "¿Tienes otra actividad para reportar hoy?"
            sub = f"Llevas {today_count} actividades registradas hoy. ¿Deseas agregar alguna más?"

        ctk.CTkLabel(
            card,
            text=headline,
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(16, 6))

        ctk.CTkLabel(
            card,
            text=sub,
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"],
            wraplength=460,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 14))

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            footer,
            text="+ Registrar ahora",
            width=136,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self._register_now,
        ).pack(side="left")

        ctk.CTkButton(
            footer,
            text="En 30 min",
            width=92,
            height=36,
            corner_radius=8,
            fg_color=COLORS["sky_soft"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["sky"],
            command=self._snooze_30,
        ).pack(side="left", padx=(8, 0))

        if on_skip_today is not None:
            ctk.CTkButton(
                footer,
                text="Omitir hoy",
                width=94,
                height=36,
                corner_radius=8,
                fg_color=COLORS["amber_soft"],
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["amber"],
                command=self._skip_today,
            ).pack(side="left", padx=(8, 0))

        ctk.CTkButton(
            footer,
            text="Cerrar",
            width=82,
            height=36,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right")

        center_window(self, 520, 265, parent)
        if sound_enabled:
            play_notification_sound()
            try:
                self.bell()
            except Exception:
                pass
        self.focus_force()

    def _register_now(self) -> None:
        self.destroy()
        self._on_register_now()

    def _snooze_30(self) -> None:
        self._on_snooze(30)
        self.destroy()

    def _skip_today(self) -> None:
        if self._on_skip_today:
            self._on_skip_today()
        self.destroy()
