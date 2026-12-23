"""Exportador profesional de informes a PDF (.pdf) para ReportFlow usando ReportLab."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import Image as RLImage
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.helpers import build_hyperlink_target, iso_to_display_date, normalize_hex_color

NAVY = colors.HexColor("#1E3A5F")
SKY_LIGHT = colors.HexColor("#BAE6FD")
ALT_ROW = colors.HexColor("#F4F6F9")
TOTAL_BG = colors.HexColor("#E2E8F0")
BORDER = colors.HexColor("#CBD5E1")
TEXT_DARK = colors.HexColor("#1E293B")
TEXT_MUTED = colors.HexColor("#64748B")
LINK_BLUE = "#0369A1"


class _NumberedCanvas(canvas.Canvas):
    """Canvas personalizado que dibuja únicamente el número de página en el pie."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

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
        self.drawRightString(page_w - 1.5 * cm, 0.85 * cm, f"Página {self._pageNumber} de {page_count}")
        self.restoreState()


def _get_activity_evidences(act: dict[str, Any]) -> list[dict[str, str]]:
    evs = act.get("evidences") or []
    if evs:
        return [e for e in evs if (e.get("url") or "").strip()]
    raw = (act.get("evidence_link") or "").strip()
    if raw:
        return [{"platform": "Otro", "url": raw, "label": ""}]
    return []


def _evidence_link_text(ev: dict[str, str], total_count: int) -> str:
    platform = (ev.get("platform") or "").strip()
    if total_count == 1 and (not platform or platform.lower() == "otro"):
        return "Abrir"
    if platform and platform.lower() != "otro":
        return f"{platform} (Abrir)"
    return "Abrir"


def export_activities_to_pdf(
    activities: list[dict[str, Any]],
    output_path: str | Path,
    metadata: dict[str, Any],
) -> Path:
    """Genera un informe PDF horizontal con logo, enlaces cortos y pie de página limpio."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    report_title = metadata.get("report_title", "Informe de Actividades")
    project_name = metadata.get("project_name", "Todos los proyectos")
    author_name = metadata.get("author_name", "Abel Daza")
    author_role = (metadata.get("author_role") or "—").strip() or "—"
    reported_months = metadata.get("reported_months", "—")
    report_date = metadata.get("report_date", metadata.get("generated_at", ""))
    report_year = metadata.get("report_year", "")
    org_logo_path = Path(metadata.get("org_logo_path", "")) if metadata.get("org_logo_path") else None
    has_logo = bool(org_logo_path and org_logo_path.exists() and org_logo_path.is_file())
    sig_path = Path(metadata.get("author_signature_path", "")) if metadata.get("author_signature_path") else None
    has_sig = bool(sig_path and sig_path.exists() and sig_path.is_file())
    include_signature = bool(metadata.get("include_signature", True))

    theme_hex = normalize_hex_color(metadata.get("report_color"), "#1E3A5F")
    theme_color = colors.HexColor(theme_hex)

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
        textColor=theme_color,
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
        textColor=theme_color,
    )
    cell_center = ParagraphStyle("RFCellCenter", parent=cell_style, alignment=TA_CENTER)
    cell_center_bold = ParagraphStyle("RFCellCenterBold", parent=cell_bold, alignment=TA_CENTER)
    header_style = ParagraphStyle(
        "RFHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=colors.white,
    )
    header_center = ParagraphStyle("RFHeaderCenter", parent=header_style, alignment=TA_CENTER)
    meta_label_style = ParagraphStyle("RFMetaLabel", parent=cell_bold, fontSize=9)
    meta_val_style = ParagraphStyle("RFMetaVal", parent=cell_style, fontSize=9)

    usable_w = landscape(A4)[0] - 3.0 * cm
    story: list[Any] = []

    # 1. Encabezado institucional con logo opcional en la esquina derecha
    org_name = (metadata.get("org_name") or "").strip()
    banner_content: list[Any] = []
    if org_name:
        banner_content.append(Paragraph(escape(org_name.upper()), org_style))
    banner_content.append(Paragraph(escape(report_title), title_style))

    logo_flowable = None
    if has_logo and org_logo_path is not None:
        try:
            with PILImage.open(org_logo_path) as im:
                w_px, h_px = im.size
            max_w, max_h = 4.2 * cm, 1.8 * cm
            scale = min(max_w / max(1, w_px), max_h / max(1, h_px))
            logo_flowable = RLImage(str(org_logo_path), width=w_px * scale, height=h_px * scale)
            logo_flowable.hAlign = "RIGHT"
        except Exception:
            logo_flowable = None

    if logo_flowable is not None:
        banner_tbl = Table([[banner_content, logo_flowable]], colWidths=[usable_w - 5.0 * cm, 5.0 * cm])
    else:
        banner_tbl = Table([[banner_content]], colWidths=[usable_w])

    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), theme_color),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(banner_tbl)

    # Ficha de metadatos (sin "Nombre de Informe", ya presente en el encabezado)
    meta_items = [
        ("Nombre de proyecto:", project_name),
        ("Responsable de informe:", author_name),
        ("Cargo de responsable:", author_role),
        ("Mes o meses reportados:", reported_months),
        ("Fecha de reporte:", report_date),
        ("Año:", report_year),
    ]
    meta_rows = [
        [Paragraph(escape(lbl), meta_label_style), Paragraph(escape(str(val)), meta_val_style)]
        for lbl, val in meta_items
    ]
    meta_tbl = Table(meta_rows, colWidths=[6.0 * cm, usable_w - 6.0 * cm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), ALT_ROW),
                ("BACKGROUND", (1, 0), (1, -1), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    story.append(meta_tbl)

    distinct_projects = {a.get("project_id") for a in activities if a.get("project_id") is not None}
    show_project_per_row = len(distinct_projects) > 1

    # 2. Detalle de Actividades
    story.append(Paragraph("1. Detalle de Actividades", section_style))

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
        if show_project_per_row:
            proj_name = (act.get("project_name") or "").strip()
            if proj_name:
                title_html += f"<br/><font size='7.8' color='#64748B'>{escape('Proyecto: ' + proj_name)}</font>"
        notes = (act.get("notes") or "").strip()
        if notes:
            title_html += f"<br/><i><font size='7.8' color='#64748B'>{escape(notes)}</font></i>"

        ev_list = _get_activity_evidences(act)
        if not ev_list:
            ev_html = "<font color='#64748B'>—</font>"
        else:
            links_html = []
            for ev in ev_list:
                target = escape(build_hyperlink_target(ev["url"]), quote=True)
                label = escape(_evidence_link_text(ev, len(ev_list)))
                links_html.append(f"<link href=\"{target}\"><font color='{LINK_BLUE}'><u>{label}</u></font></link>")
            ev_html = "<br/>".join(links_html)

        detail_data.append(
            [
                Paragraph(escape(iso_to_display_date(act.get("activity_date", ""))), cell_center_bold),
                Paragraph(title_html, cell_style),
                Paragraph(escape(str(act.get("category_name", ""))), cell_style),
                Paragraph(escape((act.get("indicator") or "—").strip() or "—"), cell_style),
                Paragraph(ev_html, cell_style),
            ]
        )

    col_widths = [2.5 * cm, 9.8 * cm, 5.0 * cm, 4.8 * cm, usable_w - 22.1 * cm]
    detail_tbl = Table(detail_data, colWidths=col_widths, repeatRows=1)
    detail_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), theme_color),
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

    # 3. Resumen Ejecutivo
    kpis = metadata.get("kpis") or {}
    total_count = int(kpis.get("total", len(activities)))
    project_count = int(kpis.get("project_count", 0))
    by_category = kpis.get("by_category", [])

    story.append(Paragraph("2. Resumen Ejecutivo", section_style))
    story.append(
        Paragraph(
            f"<b><font color='{theme_hex}'>Total de actividades reportadas:</font></b> {total_count}"
            f"&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;"
            f"<b><font color='{theme_hex}'>Proyectos incluidos:</font></b> {project_count}",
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
            ("BACKGROUND", (0, 0), (-1, 0), theme_color),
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

    # 4. Bloque de firma del responsable al final del informe
    if include_signature:
        sig_block: list[Any] = [Spacer(1, 22)]
        if has_sig and sig_path is not None:
            try:
                with PILImage.open(sig_path) as im:
                    w_px, h_px = im.size
                max_w, max_h = 5.5 * cm, 2.0 * cm
                scale = min(max_w / max(1, w_px), max_h / max(1, h_px))
                sig_img = RLImage(str(sig_path), width=w_px * scale, height=h_px * scale)
                sig_img.hAlign = "CENTER"
                sig_block.append(sig_img)
                sig_block.append(Spacer(1, 3))
            except Exception:
                pass

        sig_line_style = ParagraphStyle(
            "RFSigLine", parent=cell_center, fontSize=9, textColor=TEXT_MUTED, spaceAfter=2
        )
        sig_name_style = ParagraphStyle(
            "RFSigName", parent=cell_center_bold, fontSize=10.5, textColor=theme_color, spaceAfter=1
        )
        sig_role_style = ParagraphStyle(
            "RFSigRole", parent=cell_center, fontSize=9.2, textColor=TEXT_MUTED, spaceAfter=0
        )

        sig_block.append(Paragraph("________________________________________", sig_line_style))
        sig_block.append(Paragraph(escape(author_name), sig_name_style))
        if author_role and author_role != "—":
            sig_block.append(Paragraph(escape(author_role), sig_role_style))

        story.append(KeepTogether(sig_block))

    doc.build(story, canvasmaker=_NumberedCanvas)
    return dest
