"""Planificador de recordatorios diarios para preguntar si hay actividades por reportar."""

from __future__ import annotations

from datetime import datetime, timedelta


def _parse_hhmm(value: str, fallback: tuple[int, int]) -> tuple[int, int]:
    cleaned = (value or "").strip()
    try:
        parts = cleaned.split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except Exception:
        pass
    return fallback


def compute_daily_schedule(
    *,
    count_per_day: int,
    start_hour: str = "09:00",
    end_hour: str = "18:00",
    custom_times: str = "",
) -> list[str]:
    """Calcula la lista ordenada de horarios HH:MM para los recordatorios del día."""
    custom_clean = (custom_times or "").strip()
    if custom_clean:
        parsed: list[str] = []
        for token in custom_clean.replace(";", ",").split(","):
            token = token.strip()
            if not token:
                continue
            try:
                dt = datetime.strptime(token, "%H:%M")
                hhmm = dt.strftime("%H:%M")
                if hhmm not in parsed:
                    parsed.append(hhmm)
            except ValueError:
                continue
        if parsed:
            return sorted(parsed)

    n = max(1, min(12, int(count_per_day)))
    sh, sm = _parse_hhmm(start_hour, (9, 0))
    eh, em = _parse_hhmm(end_hour, (18, 0))
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    if end_min <= start_min:
        start_min, end_min = 9 * 60, 18 * 60

    if n == 1:
        mid = (start_min + end_min) // 2
        return [f"{mid // 60:02d}:{mid % 60:02d}"]

    # Distribuye los N avisos uniformemente dentro del horario laboral.
    span = end_min - start_min
    step = span / (n + 1)
    slots: list[str] = []
    for idx in range(1, n + 1):
        total_m = int(round(start_min + step * idx))
        total_m = max(0, min(23 * 60 + 59, total_m))
        hhmm = f"{total_m // 60:02d}:{total_m % 60:02d}"
        if hhmm not in slots:
            slots.append(hhmm)
    return sorted(slots)


class ReminderTracker:
    """Lleva el control de los recordatorios ya disparados en el día y pospuestos."""

    def __init__(self) -> None:
        self._last_date: str = datetime.now().strftime("%Y-%m-%d")
        self._fired_slots: set[str] = set()
        self._snooze_until: datetime | None = None
        self._skipped_date: str | None = None
        # Al iniciar, marca como ya pasados los horarios anteriores a la hora actual
        # para no bombardear al usuario apenas abre el programa.
        self._mark_past_slots_initialized: bool = False

    def reset_for_new_config(self) -> None:
        self._fired_slots.clear()
        self._snooze_until = None
        self._skipped_date = None
        self._mark_past_slots_initialized = False

    def snooze(self, minutes: int = 30) -> None:
        self._snooze_until = datetime.now() + timedelta(minutes=minutes)

    def skip_today(self) -> None:
        """Omite más recordatorios durante el resto del día actual."""
        self._skipped_date = datetime.now().strftime("%Y-%m-%d")
        self._snooze_until = None

    def check_due(self, settings: dict[str, str], now: datetime | None = None) -> str | None:
        """Devuelve la etiqueta del horario vencido (o 'pospuesto') si corresponde notificar."""
        if str(settings.get("reminders_enabled", "1")).strip() not in {"1", "true", "True"}:
            return None

        current = now or datetime.now()
        today_str = current.strftime("%Y-%m-%d")
        if today_str != self._last_date:
            self._last_date = today_str
            self._fired_slots.clear()
            self._snooze_until = None
            self._skipped_date = None
            self._mark_past_slots_initialized = True

        if self._skipped_date == today_str:
            return None

        if self._snooze_until is not None and current >= self._snooze_until:
            self._snooze_until = None
            return "pospuesto"

        try:
            per_day = int(settings.get("reminders_per_day", "2"))
        except ValueError:
            per_day = 2

        slots = compute_daily_schedule(
            count_per_day=per_day,
            start_hour=settings.get("reminders_start_hour", "09:00"),
            end_hour=settings.get("reminders_end_hour", "18:00"),
            custom_times=settings.get("reminders_custom_times", ""),
        )
        now_hhmm = current.strftime("%H:%M")

        if not self._mark_past_slots_initialized:
            for slot in slots:
                if slot < now_hhmm:
                    self._fired_slots.add(slot)
            self._mark_past_slots_initialized = True

        for slot in slots:
            if slot <= now_hhmm and slot not in self._fired_slots:
                self._fired_slots.add(slot)
                return slot

        return None
