"""Modales de Guía de uso del programa y sección de Autor de ReportFlow."""

from __future__ import annotations

import webbrowser
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from ui.theme import COLORS, center_window
from utils.helpers import (
    APP_AUTHOR,
    APP_AUTHOR_PHONE,
    APP_NAME,
    apply_window_icon,
    get_logo_png_path,
)
from utils.version import APP_VERSION, GITHUB_REPO


class UserGuideModal(ctk.CTkToplevel):
    """Guía visual paso a paso para aprovechar todas las funciones de ReportFlow."""

    def __init__(self, parent: ctk.CTk) -> None:
        super().__init__(parent)
        self.title(f"Guía de uso — {APP_NAME}")
        self.resizable(True, True)
        self.minsize(640, 500)
        self.transient(parent)
        apply_window_icon(self)

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        header = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=74)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="📖  Guía rápida de uso — ReportFlow",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=22, pady=(14, 2))
        ctk.CTkLabel(
            header,
            text="Aprende a organizar proyectos, registrar actividades y emitir informes en minutos",
            font=ctk.CTkFont(size=12),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x", padx=22)

        scroll = ctk.CTkScrollableFrame(wrapper, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=12)

        steps = [
            (
                "1. Organiza con Carpetas y Proyectos",
                "Usa «+ Carpeta» en el panel izquierdo para agrupar por área o año (ej. 2026 - Comunicaciones). "
                "En cada carpeta puedes pulsar el botón «+» para crear un proyecto o «✎» para editar el nombre y descripción al instante. "
                "Cada proyecto también cuenta con su botón rápido «✎» para editar sin salir de la pantalla principal.",
            ),
            (
                "2. Registra y duplica actividades",
                "Haz clic en «+ Nueva Actividad» para registrar título, proyecto, categoría, fecha (DD/MM/YYYY), indicador, enlace de evidencia y observaciones. "
                "Puedes examinar un archivo local o pegar una URL y probar el enlace directamente. "
                "Usa el botón «⧉» (Duplicar) en la tabla para registrar lotes de actividades similares en segundos.",
            ),
            (
                "3. Filtra y ordena en tiempo real",
                "Combina el buscador de texto con los filtros de Carpeta, Proyecto, Categoría y rango de fechas (Desde / Hasta). "
                "Haz clic en cualquier encabezado de la tabla (Fecha, Título, Categoría, Proyecto, Indicador) para cambiar el orden. "
                "Las tarjetas KPI se actualizan automáticamente con la vista filtrada.",
            ),
            (
                "4. Exporta informes en Word, PDF y Excel",
                "Los informes se generan exactamente con las actividades visibles en tu filtro actual. "
                "Antes de guardar, puedes verificar el Nombre de Informe, Nombre de proyecto, Responsable, Cargo, Mes(es) reportados y Año. "
                "El informe muestra primero el Detalle de actividades (con enlaces clicables reales) y luego el Resumen ejecutivo.",
            ),
            (
                "5. Recordatorios diarios y Respaldo de datos",
                "En Configuración → Recordatorios puedes elegir cuántas veces al día (1 a 6) o en qué horas exactas deseas que ReportFlow te pregunte si tienes algo que reportar. "
                "Tu base de datos se guarda localmente en %APPDATA%\\ReportFlow\\reportflow.db y puedes respaldarla o restaurarla manualmente desde Configuración → Respaldo BD.",
            ),
            (
                "6. Actualizaciones automáticas",
                "Al abrir ReportFlow, el programa verifica silenciosamente si existe una nueva versión en GitHub Releases. "
                "Cuando haya una actualización, podrás descargar e instalar la nueva versión sin perder tus datos.",
            ),
        ]

        for title, desc in steps:
            card = ctk.CTkFrame(
                scroll,
                fg_color=COLORS["bg_card"],
                corner_radius=12,
                border_width=1,
                border_color=COLORS["border"],
            )
            card.pack(fill="x", pady=5)

            ctk.CTkLabel(
                card,
                text=title,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=COLORS["navy"] if ctk.get_appearance_mode() == "Light" else COLORS["sky"],
                anchor="w",
            ).pack(fill="x", padx=16, pady=(12, 4))

            ctk.CTkLabel(
                card,
                text=desc,
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text_secondary"],
                justify="left",
                wraplength=630,
                anchor="w",
            ).pack(fill="x", padx=16, pady=(0, 12))

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            footer,
            text="Entendido",
            width=120,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=self.destroy,
        ).pack(side="right")

        center_window(self, 720, 580, parent)
        self.grab_set()
        self.focus_force()


class AuthorModal(ctk.CTkToplevel):
    """Ventana con la información del autor y contacto del programa."""

    def __init__(self, parent: ctk.CTk) -> None:
        super().__init__(parent)
        self.title(f"Autor del programa — {APP_NAME}")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        self._logo_img: ctk.CTkImage | None = None

        wrapper = ctk.CTkFrame(self, fg_color=COLORS["bg_app"], corner_radius=0)
        wrapper.pack(fill="both", expand=True)

        banner = ctk.CTkFrame(wrapper, fg_color=COLORS["navy"], corner_radius=0, height=118)
        banner.pack(fill="x")
        banner.pack_propagate(False)

        banner_inner = ctk.CTkFrame(banner, fg_color="transparent")
        banner_inner.pack(expand=True, padx=22, pady=16)

        logo_path = get_logo_png_path()
        if logo_path.exists():
            try:
                pil = Image.open(logo_path)
                self._logo_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(56, 56))
                ctk.CTkLabel(banner_inner, image=self._logo_img, text="").pack(side="left", padx=(0, 14))
            except Exception:
                pass

        txt_box = ctk.CTkFrame(banner_inner, fg_color="transparent")
        txt_box.pack(side="left")
        ctk.CTkLabel(
            txt_box,
            text=f"{APP_NAME}  v{APP_VERSION}",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            txt_box,
            text="Gestión de actividades e informes profesionales",
            font=ctk.CTkFont(size=12),
            text_color="#BAE6FD",
            anchor="w",
        ).pack(fill="x")

        card = ctk.CTkFrame(
            wrapper,
            fg_color=COLORS["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            card,
            text="Desarrollado por",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 2))

        ctk.CTkLabel(
            card,
            text=APP_AUTHOR,
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 12))

        phone_row = ctk.CTkFrame(card, fg_color=COLORS["bg_card_alt"], corner_radius=10)
        phone_row.pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(
            phone_row,
            text=f"📱  Teléfono / WhatsApp:  {APP_AUTHOR_PHONE}",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(side="left", padx=12, pady=10, fill="x", expand=True)

        ctk.CTkButton(
            phone_row,
            text="Copiar",
            width=70,
            height=28,
            corner_radius=6,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._copy_phone,
        ).pack(side="right", padx=(4, 10), pady=8)

        action_row = ctk.CTkFrame(card, fg_color="transparent")
        action_row.pack(fill="x", padx=18, pady=(6, 14))

        ctk.CTkButton(
            action_row,
            text="💬  Contactar por WhatsApp",
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["success"],
            hover_color=COLORS["success_hover"],
            command=lambda: webbrowser.open("https://wa.me/51994447715", new=2),
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            action_row,
            text="🌐  GitHub",
            width=120,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["navy"],
            hover_color=COLORS["navy_hover"],
            command=lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}", new=2),
        ).pack(side="left", padx=(6, 0))

        footer = ctk.CTkFrame(wrapper, fg_color="transparent")
        footer.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="Cerrar",
            width=100,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self.destroy,
        ).pack(side="right")

        center_window(self, 490, 385, parent)
        self.grab_set()
        self.focus_force()

    def _copy_phone(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(APP_AUTHOR_PHONE)
        messagebox.showinfo("Copiado", f"Número {APP_AUTHOR_PHONE} copiado al portapapeles.", parent=self)
