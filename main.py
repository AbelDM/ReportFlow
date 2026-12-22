"""Punto de entrada principal de ReportFlow.

Autor: Abel Daza
"""

from __future__ import annotations

import sys

from utils.helpers import (
    APP_USER_MODEL_ID,
    get_icon_path,
    set_windows_app_user_model_id,
)


def _ensure_icons_in_dev() -> None:
    """En desarrollo, regenera assets/app_icon.* si todavía no existen."""
    if getattr(sys, "frozen", False):
        return
    if not get_icon_path().exists():
        try:
            from utils.generate_icon import generate_icons

            generate_icons()
        except Exception:
            pass


def main() -> None:
    set_windows_app_user_model_id(APP_USER_MODEL_ID)
    _ensure_icons_in_dev()

    from ui.app import ReportFlowApp

    app = ReportFlowApp()
    app.mainloop()


if __name__ == "__main__":
    main()
