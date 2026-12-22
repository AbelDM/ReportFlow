"""Exportador de informes a Microsoft Excel (.xlsx) para ReportFlow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from utils.helpers import build_hyperlink_target, iso_to_display_date

NAVY_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
ALT_FILL = PatternFill(start_color="F4F6F9", end_color="F4F6F9", fill_type="solid")
TOTAL_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="1E3A5F")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="1E3A5F")
LINK_FONT = Font(name="Calibri", size=10, color="0369A1", underline="single")
META_LABEL_FONT = Font(name="Calibri", size=10, bold=True, color="1E3A5F")
META_VALUE_FONT = Font(name="Calibri", size=10, color="1E293B")


def _auto_fit_columns(ws, min_width: int = 12, max_width: int = 48) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            if cell.value is None:
                continue
            text = str(cell.value)
            if text.startswith("="):
                continue
            line_max = max((len(line) for line in text.splitlines()), default=0)
            if line_max > longest:
                longest = line_max
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, longest + 4))


def export_activities_to_xlsx(
    activities: list[dict[str, Any]],
    output_path: str | Path,
    metadata: dict[str, Any],
) -> Path:
    """Exporta las actividades (Hoja 1: Datos + Detalle) y Resumen Ejecutivo (Hoja 2)."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()

    report_title = metadata.get("report_title", "Informe de Actividades")
    project_name = metadata.get("project_name", "Todos los proyectos")
    author_name = metadata.get("author_name", "Abel Daza")
    author_role = (metadata.get("author_role") or "—").strip() or "—"
    reported_months = metadata.get("reported_months", "—")
    report_date = metadata.get("report_date", metadata.get("generated_at", ""))
    report_year = metadata.get("report_year", "")
    org_name = (metadata.get("org_name") or "").strip()

    # ------------------------------------------------------------------
    # Hoja 1: Detalle de Actividades (con ficha de 7 datos generales arriba)
    # ------------------------------------------------------------------
    ws = wb.active
    ws.title = "Actividades"
    ws.views.sheetView[0].showGridLines = True

    banner_text = f"{org_name} — {report_title}" if org_name else report_title
    ws.merge_cells("A1:H1")
    title_cell = ws["A1"]
    title_cell.value = banner_text
    title_cell.font = TITLE_FONT
    title_cell.fill = NAVY_FILL
    title_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    # Los 7 campos en el orden exacto solicitado
    meta_rows = [
        ("Nombre de Informe", report_title),
        ("Nombre de proyecto", project_name),
        ("Responsable de informe", author_name),
        ("Cargo de responsable", author_role),
        ("Mes o meses reportados", reported_months),
        ("Fecha de reporte", report_date),
        ("Año", report_year),
    ]
    for idx, (label, val) in enumerate(meta_rows, start=2):
        ws.row_dimensions[idx].height = 20
        ws.merge_cells(start_row=idx, start_column=1, end_row=idx, end_column=2)
        ws.merge_cells(start_row=idx, start_column=3, end_row=idx, end_column=8)
        c_lbl = ws.cell(row=idx, column=1, value=f"{label}:")
        c_lbl.font = META_LABEL_FONT
        c_lbl.fill = SUBHEADER_FILL
        c_lbl.alignment = Alignment(horizontal="left", vertical="center", indent=1)

        c_val = ws.cell(row=idx, column=3, value=str(val))
        c_val.font = META_VALUE_FONT
        c_val.alignment = Alignment(horizontal="left", vertical="center")

        for col_i in range(1, 9):
            ws.cell(row=idx, column=col_i).border = THIN_BORDER

    section_row = 10
    ws.cell(row=section_row, column=1, value="1. Detalle de Actividades").font = SECTION_FONT
    ws.row_dimensions[section_row].height = 22

    header_row_idx = 11
    headers = [
        "Fecha",
        "Título de actividad",
        "Categoría",
        "Proyecto",
        "Carpeta",
        "Indicador",
        "Evidencia",
        "Observaciones",
    ]
    ws.row_dimensions[header_row_idx].height = 24
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=header_row_idx, column=col_idx, value=header)
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(
            horizontal="center" if col_idx == 1 else "left",
            vertical="center",
        )

    for offset, act in enumerate(activities, start=1):
        r_idx = header_row_idx + offset
        ws.row_dimensions[r_idx].height = 22
        is_alt = offset % 2 == 0

        row_values = [
            iso_to_display_date(act.get("activity_date", "")),
            act.get("title", ""),
            act.get("category_name", ""),
            act.get("project_name", ""),
            act.get("folder_name", ""),
            act.get("indicator", "") or "",
            act.get("evidence_link", "") or "",
            act.get("notes", "") or "",
        ]
        for col_idx, val in enumerate(row_values, start=1):
            cell = ws.cell(row=r_idx, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if is_alt:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(
                horizontal="center" if col_idx == 1 else "left",
                vertical="top",
                wrap_text=col_idx in (2, 3, 6, 8),
            )
            if col_idx == 7 and val:
                cell.hyperlink = build_hyperlink_target(val)
                cell.font = LINK_FONT

    last_row_idx = header_row_idx + len(activities)
    ws.auto_filter.ref = f"A{header_row_idx}:H{max(header_row_idx, last_row_idx)}"
    ws.freeze_panes = f"A{header_row_idx + 1}"
    _auto_fit_columns(ws, min_width=13, max_width=46)
    ws.column_dimensions["A"].width = 14

    # ------------------------------------------------------------------
    # Hoja 2: Resumen Ejecutivo
    # ------------------------------------------------------------------
    ws_sum = wb.create_sheet(title="Resumen")
    ws_sum.views.sheetView[0].showGridLines = True

    kpis = metadata.get("kpis") or {}
    total_count = int(kpis.get("total", len(activities)))
    project_count = int(kpis.get("project_count", 0))
    top_category = kpis.get("top_category", "—")
    by_category = kpis.get("by_category", [])
    by_project = kpis.get("by_project", [])

    ws_sum.merge_cells("A1:C1")
    ws_sum["A1"].value = f"2. Resumen Ejecutivo — {report_title}"
    ws_sum["A1"].font = TITLE_FONT
    ws_sum["A1"].fill = NAVY_FILL
    ws_sum["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_sum.row_dimensions[1].height = 28

    kpi_rows = [
        ("Total de actividades", total_count),
        ("Proyectos incluidos", project_count),
        ("Categoría más frecuente", top_category),
    ]
    for r_i, (k_label, k_val) in enumerate(kpi_rows, start=3):
        c1 = ws_sum.cell(row=r_i, column=1, value=k_label)
        c2 = ws_sum.cell(row=r_i, column=2, value=k_val)
        c1.font = BOLD_FONT
        c1.fill = SUBHEADER_FILL
        c1.border = THIN_BORDER
        c2.font = BODY_FONT
        c2.border = THIN_BORDER
        c2.alignment = Alignment(horizontal="center" if isinstance(k_val, int) else "left")

    cat_title_row = 7
    ws_sum.cell(row=cat_title_row, column=1, value="Distribución por Categoría").font = SECTION_FONT
    cat_hdr_row = cat_title_row + 1
    for c_i, text in enumerate(["Categoría", "Cantidad", "Porcentaje"], start=1):
        cell = ws_sum.cell(row=cat_hdr_row, column=c_i, value=text)
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center", vertical="center")

    cat_start = cat_hdr_row + 1
    for idx, item in enumerate(by_category):
        r_i = cat_start + idx
        c1 = ws_sum.cell(row=r_i, column=1, value=item["category"])
        c2 = ws_sum.cell(row=r_i, column=2, value=int(item["count"]))
        c3 = ws_sum.cell(row=r_i, column=3, value=(item["count"] / total_count) if total_count else 0.0)
        c3.number_format = "0.0%"
        for c_i, cell in enumerate((c1, c2, c3), start=1):
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center")

    cat_end = max(cat_start, cat_start + len(by_category) - 1)
    cat_total_row = cat_start + len(by_category)
    ws_sum.cell(row=cat_total_row, column=1, value="Total").font = BOLD_FONT
    ws_sum.cell(
        row=cat_total_row,
        column=2,
        value=f"=SUM(B{cat_start}:B{cat_end})" if by_category else 0,
    ).font = BOLD_FONT
    c_tot_pct = ws_sum.cell(row=cat_total_row, column=3, value=1.0 if by_category else 0.0)
    c_tot_pct.font = BOLD_FONT
    c_tot_pct.number_format = "0.0%"
    for c_i in range(1, 4):
        cell = ws_sum.cell(row=cat_total_row, column=c_i)
        cell.fill = TOTAL_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center")

    proj_title_row = cat_total_row + 3
    ws_sum.cell(row=proj_title_row, column=1, value="Distribución por Proyecto").font = SECTION_FONT
    proj_hdr_row = proj_title_row + 1
    for c_i, text in enumerate(["Proyecto", "Cantidad", "Porcentaje"], start=1):
        cell = ws_sum.cell(row=proj_hdr_row, column=c_i, value=text)
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center", vertical="center")

    proj_start = proj_hdr_row + 1
    for idx, item in enumerate(by_project):
        r_i = proj_start + idx
        c1 = ws_sum.cell(row=r_i, column=1, value=item["project"])
        c2 = ws_sum.cell(row=r_i, column=2, value=int(item["count"]))
        c3 = ws_sum.cell(row=r_i, column=3, value=(item["count"] / total_count) if total_count else 0.0)
        c3.number_format = "0.0%"
        for c_i, cell in enumerate((c1, c2, c3), start=1):
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center")

    proj_end = max(proj_start, proj_start + len(by_project) - 1)
    proj_total_row = proj_start + len(by_project)
    ws_sum.cell(row=proj_total_row, column=1, value="Total").font = BOLD_FONT
    ws_sum.cell(
        row=proj_total_row,
        column=2,
        value=f"=SUM(B{proj_start}:B{proj_end})" if by_project else 0,
    ).font = BOLD_FONT
    c_proj_pct = ws_sum.cell(row=proj_total_row, column=3, value=1.0 if by_project else 0.0)
    c_proj_pct.font = BOLD_FONT
    c_proj_pct.number_format = "0.0%"
    for c_i in range(1, 4):
        cell = ws_sum.cell(row=proj_total_row, column=c_i)
        cell.fill = TOTAL_FILL
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="left" if c_i == 1 else "center")

    _auto_fit_columns(ws_sum, min_width=16, max_width=52)

    wb.save(str(dest))
    return dest
