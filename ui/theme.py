"""Paleta de colores, utilidades de ventanas y selector de fechas para ReportFlow."""

from __future__ import annotations

from datetime import date, datetime
from typing import Callable

import customtkinter as ctk
from tkcalendar import Calendar

from utils.helpers import apply_window_icon, display_to_iso_date, iso_to_display_date

# Paleta corporativa moderna (tuplas (Modo Claro, Modo Oscuro))
COLORS = {
    "bg_app": ("#F4F7FB", "#0B1120"),
    "bg_sidebar": ("#FFFFFF", "#111A2E"),
    "bg_card": ("#FFFFFF", "#162033"),
    "bg_card_alt": ("#F8FAFC", "#1B2740"),
    "bg_input": ("#FFFFFF", "#0F172A"),
    "bg_hover": ("#E8EEF6", "#23324D"),
    "bg_active": ("#DBEAFE", "#1E3A5F"),
    "border": ("#E2E8F0", "#26354F"),
    "text_primary": ("#0F172A", "#F8FAFC"),
    "text_secondary": ("#475569", "#94A3B8"),
    "text_muted": ("#64748B", "#64748B"),
    "navy": ("#1E3A5F", "#1E3A5F"),
    "navy_hover": ("#152A45", "#2A4D7C"),
    "primary": ("#2563EB", "#3B82F6"),
    "primary_hover": ("#1D4ED8", "#2563EB"),
    "sky": ("#0284C7", "#38BDF8"),
    "sky_soft": ("#E0F2FE", "#14304B"),
    "success": ("#15803D", "#16A34A"),
    "success_hover": ("#166534", "#15803D"),
    "danger": ("#DC2626", "#EF4444"),
    "danger_hover": ("#B91C1C", "#DC2626"),
    "amber_soft": ("#FEF3C7", "#3B2F13"),
    "amber": ("#B45309", "#FBBF24"),
    "badge_bg": ("#EFF6FF", "#1E3A5F"),
    "badge_text": ("#1E40AF", "#BAE6FD"),
}


def center_window(
    window: ctk.CTk | ctk.CTkToplevel,
    width: int,
    height: int,
    parent: ctk.CTk | ctk.CTkToplevel | None = None,
) -> None:
    """Centra una ventana respecto a su padre o respecto a la pantalla."""
    window.update_idletasks()
    if parent is not None:
        try:
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            x = max(20, px + (pw - width) // 2)
            y = max(20, py + (ph - height) // 2)
            window.geometry(f"{width}x{height}+{x}+{y}")
            return
        except Exception:
            pass

    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    x = max(20, (screen_w - width) // 2)
    y = max(20, (screen_h - height) // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")


class DatePickerField(ctk.CTkFrame):
    """Campo de fecha DD/MM/YYYY con calendario emergente limpio para CustomTkinter."""

    def __init__(
        self,
        master,
        *,
        initial_iso: str = "",
        placeholder: str = "DD/MM/YYYY",
        allow_clear: bool = False,
        on_change: Callable[[str], None] | None = None,
        width: int = 150,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self._on_change = on_change
        self._popup: ctk.CTkToplevel | None = None

        self.var = ctk.StringVar(value=iso_to_display_date(initial_iso) if initial_iso else "")

        self.entry = ctk.CTkEntry(
            self,
            textvariable=self.var,
            placeholder_text=placeholder,
            width=width - (62 if allow_clear else 34),
            height=34,
            corner_radius=8,
        )
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<FocusOut>", self._handle_manual_change)
        self.entry.bind("<Return>", self._handle_manual_change)

        self.cal_btn = ctk.CTkButton(
            self,
            text="📅",
            width=32,
            height=34,
            corner_radius=8,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=self._open_calendar,
        )
        self.cal_btn.pack(side="left", padx=(4, 0))

        if allow_clear:
            self.clear_btn = ctk.CTkButton(
                self,
                text="✕",
                width=26,
                height=34,
                corner_radius=8,
                fg_color="transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_secondary"],
                command=self.clear,
            )
            self.clear_btn.pack(side="left", padx=(2, 0))

    def _notify(self) -> None:
        if self._on_change:
            self._on_change(self.get_iso_or_empty())

    def _handle_manual_change(self, _event=None) -> None:
        raw = self.var.get().strip()
        if not raw:
            self._notify()
            return
        try:
            iso = display_to_iso_date(raw)
            self.var.set(iso_to_display_date(iso))
            self._notify()
        except ValueError:
            pass

    def _open_calendar(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.focus()
            return

        current = date.today()
        iso = self.get_iso_or_empty()
        if iso:
            try:
                current = datetime.strptime(iso, "%Y-%m-%d").date()
            except ValueError:
                pass

        popup = ctk.CTkToplevel(self)
        self._popup = popup
        popup.title("Seleccionar fecha")
        popup.resizable(False, False)
        popup.transient(self.winfo_toplevel())
        apply_window_icon(popup)

        is_dark = ctk.get_appearance_mode().lower() == "dark"
        cal_kwargs = {
            "selectmode": "day",
            "year": current.year,
            "month": current.month,
            "day": current.day,
            "date_pattern": "dd/mm/yyyy",
            "background": "#1E3A5F",
            "foreground": "#FFFFFF",
            "headersbackground": "#0F172A" if is_dark else "#E2E8F0",
            "headersforeground": "#F8FAFC" if is_dark else "#0F172A",
            "normalbackground": "#1E293B" if is_dark else "#FFFFFF",
            "normalforeground": "#F8FAFC" if is_dark else "#0F172A",
            "weekendbackground": "#172033" if is_dark else "#F8FAFC",
            "weekendforeground": "#38BDF8" if is_dark else "#1E3A5F",
            "othermonthbackground": "#0F172A" if is_dark else "#F1F5F9",
            "othermonthforeground": "#64748B",
            "selectbackground": "#2563EB",
            "selectforeground": "#FFFFFF",
            "bordercolor": "#334155" if is_dark else "#CBD5E1",
        }

        container = ctk.CTkFrame(popup, fg_color=COLORS["bg_card"], corner_radius=10)
        container.pack(fill="both", expand=True, padx=10, pady=10)

        try:
            cal = Calendar(container, locale="es_ES", **cal_kwargs)
        except Exception:
            cal = Calendar(container, **cal_kwargs)
        cal.pack(padx=8, pady=(8, 6))

        btn_row = ctk.CTkFrame(container, fg_color="transparent")
        btn_row.pack(fill="x", padx=8, pady=(0, 8))

        def _select_today() -> None:
            today = date.today()
            cal.selection_set(today)
            self.var.set(today.strftime("%d/%m/%Y"))
            popup.destroy()
            self._notify()

        def _confirm() -> None:
            self.var.set(cal.get_date())
            popup.destroy()
            self._notify()

        ctk.CTkButton(
            btn_row,
            text="Hoy",
            width=72,
            height=30,
            fg_color=COLORS["bg_hover"],
            hover_color=COLORS["bg_active"],
            text_color=COLORS["text_primary"],
            command=_select_today,
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="Aceptar",
            width=96,
            height=30,
            fg_color=COLORS["primary"],
            hover_color=COLORS["primary_hover"],
            command=_confirm,
        ).pack(side="right")

        cal.bind("<<CalendarSelected>>", lambda _e: _confirm())

        # Posicionar cerca del campo
        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 4
        popup.update_idletasks()
        pw = max(290, popup.winfo_reqwidth())
        ph = max(270, popup.winfo_reqheight())
        screen_w = popup.winfo_screenwidth()
        screen_h = popup.winfo_screenheight()
        x = min(max(10, x), screen_w - pw - 16)
        y = min(max(10, y), screen_h - ph - 48)
        popup.geometry(f"{pw}x{ph}+{x}+{y}")
        popup.grab_set()
        popup.focus_force()

    def clear(self) -> None:
        self.var.set("")
        self._notify()

    def set_iso(self, iso_date: str | None) -> None:
        self.var.set(iso_to_display_date(iso_date) if iso_date else "")

    def get_display(self) -> str:
        return self.var.get().strip()

    def get_iso(self) -> str:
        """Devuelve la fecha en ISO YYYY-MM-DD o lanza ValueError si es inválida."""
        return display_to_iso_date(self.var.get())

    def get_iso_or_empty(self) -> str:
        raw = self.var.get().strip()
        if not raw:
            return ""
        try:
            return display_to_iso_date(raw)
        except ValueError:
            return ""
