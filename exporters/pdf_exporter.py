"""Exportador profesional de informes a PDF (.pdf) para ReportFlow usando ReportLab."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.helpers import (
    APP_NAME,
    build_hyperlink_target,
    classify_evidence,
    iso_to_display_date,
    truncate_text,
)

NAVY = colors.HexColor("#1E3A5F")
SKY = colors.HexColor("#38BDF8")
SKY_LIGHT = colors.HexColor("#BAE6FD")
ALT_ROW = colors.HexColor("#F4F6F9")
TOTAL_BG = colors.HexColor("#E2E8F0")
BORDER = colors.HexColor("#CBD5E1")
TEXT_DARK = colors.HexColor("#1E293B")
TEXT_MUTED = colors.HexColor("#64748B")
LINK_BLUE = "#0369A1"


class _NumberedCanvas(canvas.Canvas):
    """Canvas personalizado que dibuja el pie de página con 'Página X de Y'."""

    def __init__(self, *args, author_name: str = "Abel Daza", **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._author_name = author_name

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int) -> None:
        self.saveState()
        self.setFont("Helvetica", 8.5)
        self.setFillColor(TEXT_MUTED)
        page_w = self._pagesize[0]
        text = f"{APP_NAME}  |  Autor: {self._author_name}  |  Página {self._pageNumber} de {page_count}"
        self.drawRightString(page_w - 1.5 * cm, 0.85 * cm, text)
        self.restoreState()


def export_activities_to_pdf(
    activities: list[dict[str, Any]],
    output_path: str | Path,
    metadata: dict[str, Any],
) -> Path:
    """Genera un informe PDF horizontal con resumen por categoría e hipervínculos clicables."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    author_name = metadata.get("author_name", "Abel Daza")
    report_title = metadata.get("report_title", "Informe de Actividades")

    doc = SimpleDocTemplate(
        str(dest),
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.5 * cm,
        title=report_title,
        author=author_name,
    )

    styles = getSampleStyleSheet()
    org_style = ParagraphStyle(
        "RFOrg",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=SKY_LIGHT,
    )
    title_style = ParagraphStyle(
        "RFTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16.5,
        leading=20,
        textColor=colors.white,
        spaceAfter=0,
    )
    section_style = ParagraphStyle(
        "RFSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=NAVY,
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "RFCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.8,
        leading=11.5,
        textColor=TEXT_DARK,
    )
    cell_bold = ParagraphStyle(
        "RFCellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=NAVY,
    )
    cell_center = ParagraphStyle(
        "RFCellCenter",
        parent=cell_style,
        alignment=TA_CENTER,
    )
    cell_center_bold = ParagraphStyle(
        "RFCellCenterBold",
        parent=cell_bold,
        alignment=TA_CENTER,
    )
    header_style = ParagraphStyle(
        "RFHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=colors.white,
    )
    header_center = ParagraphStyle(
        "RFHeaderCenter",
        parent=header_style,
        alignment=TA_CENTER,
    )
    meta_label_style = ParagraphStyle(
        "RFMetaLabel",
        parent=cell_bold,
        fontSize=9,
    )
    meta_val_style = ParagraphStyle(
        "RFMetaVal",
        parent=cell_style,
        fontSize=9,
    )

    usable_w = landscape(A4)[0] - 3.0 * cm  # ~26.7 cm
    story: list[Any] = []

    # 1. Encabezado institucional
    org_name = (metadata.get("org_name") or "").strip()
    banner_content: list[Any] = []
    if org_name:
        banner_content.append(Paragraph(escape(org_name.upper()), org_style))
    banner_content.append(Paragraph(escape(report_title), title_style))

    banner_tbl = Table([[banner_content]], colWidths=[usable_w])
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.append(banner_tbl)

    # Tabla de metadatos
    meta_rows = [
        [
            Paragraph("Alcance:", meta_label_style),
            Paragraph(escape(str(metadata.get("scope", "Todas las carpetas y proyectos"))), meta_val_style),
            Paragraph("Fecha de generación:", meta_label_style),
            Paragraph(escape(str(metadata.get("generated_at", ""))), meta_val_style),
        ],
        [
            Paragraph("Rango de fechas:", meta_label_style),
            Paragraph(escape(str(metadata.get("date_range", "Todas las fechas"))), meta_val_style),
            Paragraph("Responsable / Autor:", meta_label_style),
            Paragraph(escape(str(author_name)), meta_val_style),
        ],
    ]
    meta_tbl = Table(meta_rows, colWidths=[3.6 * cm, 10.0 * cm, 4.0 * cm, usable_w - 17.6 * cm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), ALT_ROW),
                ("BACKGROUND", (2, 0), (2, -1), ALT_ROW),
                ("BACKGROUND", (1, 0), (1, -1), colors.white),
                ("BACKGROUND", (3, 0), (3, -1), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_tbl)

    # 2. Resumen Ejecutivo
    kpis = metadata.get("kpis") or {}
    total_count = int(kpis.get("total", len(activities)))
    project_count = int(kpis.get("project_count", 0))
    by_category = kpis.get("by_category", [])

    story.append(Paragraph("1. Resumen Ejecutivo", section_style))
    story.append(
        Paragraph(
            f"<b><font color='#1E3A5F'>Total de actividades reportadas:</font></b> {total_count}"
            f"&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;"
            f"<b><font color='#1E3A5F'>Proyectos incluidos:</font></b> {project_count}",
            cell_style,
        )
    )
    story.append(Spacer(1, 6))

    if by_category:
        cat_data: list[list[Any]] = [
            [
                Paragraph("Categoría / Tipo de actividad", header_style),
                Paragraph("Cantidad", header_center),
                Paragraph("Porcentaje", header_center),
            ]
        ]
        for item in by_category:
            cat_data.append(
                [
                    Paragraph(escape(str(item["category"])), cell_style),
                    Paragraph(str(item["count"]), cell_center),
                    Paragraph(f"{item['percentage']:.1f}%", cell_center),
                ]
            )
        cat_data.append(
            [
                Paragraph("Total", cell_bold),
                Paragraph(str(total_count), cell_center_bold),
                Paragraph("100.0%", cell_center_bold),
            ]
        )

        cat_tbl = Table(cat_data, colWidths=[14.2 * cm, 3.2 * cm, 3.3 * cm], repeatRows=1, hAlign="LEFT")
        cat_style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("BACKGROUND", (0, -1), (-1, -1), TOTAL_BG),
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        for r_i in range(1, len(cat_data) - 1):
            if r_i % 2 == 0:
                cat_style_cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), ALT_ROW))
        cat_tbl.setStyle(TableStyle(cat_style_cmds))
        story.append(cat_tbl)

    # 3. Detalle de Actividades
    story.append(Paragraph("2. Detalle de Actividades", section_style))

    detail_data: list[list[Any]] = [
        [
            Paragraph("Fecha", header_center),
            Paragraph("Actividad", header_style),
            Paragraph("Categoría", header_style),
            Paragraph("Indicador", header_style),
            Paragraph("Evidencia", header_style),
        ]
    ]

    for act in activities:
        title_html = f"<b>{escape(str(act.get('title', '')))}</b>"
        proj_name = (act.get("project_name") or "").strip()
        folder_name = (act.get("folder_name") or "").strip()
        if proj_name:
            proj_line = f"Proyecto: {proj_name}" + (f" ({folder_name})" if folder_name else "")
            title_html += f"<br/><font size='7.8' color='#64748B'>{escape(proj_line)}</font>"
        notes = (act.get("notes") or "").strip()
        if notes:
            title_html += f"<br/><i><font size='7.8' color='#64748B'>{escape(notes)}</font></i>"

        ev_raw = (act.get("evidence_link") or "").strip()
        if ev_raw:
            target = escape(build_hyperlink_target(ev_raw), quote=True)
            ev_kind = classify_evidence(ev_raw)
            if ev_kind == "url":
                label = escape(truncate_text(ev_raw, 40))
            else:
                label = escape(truncate_text(Path(ev_raw).name or ev_raw, 40))
            ev_html = f"<link href=\"{target}\"><font color='{LINK_BLUE}'><u>{label}</u></font></link>"
        else:
            ev_html = "<font color='#64748B'>—</font>"

        detail_data.append(
            [
                Paragraph(escape(iso_to_display_date(act.get("activity_date", ""))), cell_center_bold),
                Paragraph(title_html, cell_style),
                Paragraph(escape(str(act.get("category_name", ""))), cell_style),
                Paragraph(escape((act.get("indicator") or "—").strip() or "—"), cell_style),
                Paragraph(ev_html, cell_style),
            ]
        )

    col_widths = [2.5 * cm, 8.9 * cm, 5.0 * cm, 4.6 * cm, usable_w - 21.0 * cm]
    detail_tbl = Table(detail_data, colWidths=col_widths, repeatRows=1)
    detail_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER),
        ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
        ("VALIGN", (0, 1), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for r_i in range(1, len(detail_data)):
        if r_i % 2 == 0:
            detail_cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), ALT_ROW))
    detail_tbl.setStyle(TableStyle(detail_cmds))
    story.append(detail_tbl)

    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(*a, author_name=author_name, **kw),
    )
    return dest
