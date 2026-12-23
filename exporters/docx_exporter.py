"""Exportador profesional de informes a Microsoft Word (.docx) para ReportFlow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image as PILImage

from utils.helpers import build_hyperlink_target, iso_to_display_date, normalize_hex_color

NAVY_HEX = "1E3A5F"
SKY_HEX = "38BDF8"
ALT_ROW_HEX = "F4F6F9"
BORDER_HEX = "CBD5E1"
WHITE_HEX = "FFFFFF"
LINK_HEX = "0369A1"

NAVY_RGB = RGBColor(0x1E, 0x3A, 0x5F)
TEXT_RGB = RGBColor(0x1E, 0x29, 0x3B)
MUTED_RGB = RGBColor(0x64, 0x74, 0x8B)
WHITE_RGB = RGBColor(0xFF, 0xFF, 0xFF)
SKY_LIGHT_RGB = RGBColor(0xBA, 0xE6, 0xFD)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for existing in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(existing)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _set_cell_margins(cell, top: int = 85, bottom: int = 85, left: int = 120, right: int = 120) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for existing in tc_pr.findall(qn("w:tcMar")):
        tc_pr.remove(existing)
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table, color_hex: str = BORDER_HEX, size: str = "4") -> None:
    tbl_pr = table._tbl.tblPr
    for existing in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{size}" w:space="0" w:color="{color_hex}"/>'
        f'  <w:bottom w:val="single" w:sz="{size}" w:space="0" w:color="{color_hex}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="single" w:sz="{size}" w:space="0" w:color="{color_hex}"/>'
        f'  <w:insideV w:val="single" w:sz="2" w:space="0" w:color="E2E8F0"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_no_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    for existing in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(existing)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="none"/><w:bottom w:val="none"/>'
        '  <w:left w:val="none"/><w:right w:val="none"/>'
        '  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_row_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def _set_row_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def _add_hyperlink(paragraph, target_uri: str, display_text: str, font_size_pt: float = 9.0) -> None:
    """Inserta un hipervínculo clicable real mediante XML (w:hyperlink)."""
    part = paragraph.part
    r_id = part.relate_to(target_uri, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    hyperlink.set(qn("w:history"), "1")

    run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")

    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), "Calibri")
    r_fonts.set(qn("w:hAnsi"), "Calibri")
    r_pr.append(r_fonts)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), LINK_HEX)
    r_pr.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    r_pr.append(underline)

    sz_val = str(int(font_size_pt * 2))
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), sz_val)
    r_pr.append(sz)

    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), sz_val)
    r_pr.append(sz_cs)

    run.append(r_pr)

    text_el = OxmlElement("w:t")
    text_el.set(qn("xml:space"), "preserve")
    text_el.text = display_text
    run.append(text_el)

    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _add_page_number_field(paragraph, field_name: str) -> None:
    run = paragraph.add_run()
    run.font.name = "Calibri"
    run.font.size = Pt(8.5)
    run.font.color.rgb = MUTED_RGB

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def _configure_footer(section) -> None:
    """Pie de página limpio: únicamente numeración de página."""
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(4)

    r1 = p.add_run("Página ")
    r1.font.name = "Calibri"
    r1.font.size = Pt(8.5)
    r1.font.color.rgb = MUTED_RGB
    _add_page_number_field(p, "PAGE")

    r2 = p.add_run(" de ")
    r2.font.name = "Calibri"
    r2.font.size = Pt(8.5)
    r2.font.color.rgb = MUTED_RGB
    _add_page_number_field(p, "NUMPAGES")


def _add_section_heading(doc: Document, title: str, accent_rgb: RGBColor = NAVY_RGB) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True

    p_pr = p._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="10" w:space="3" w:color="{SKY_HEX}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)

    run = p.add_run(title)
    run.font.name = "Calibri"
    run.font.size = Pt(12.5)
    run.font.bold = True
    run.font.color.rgb = accent_rgb


def _hex_to_rgb(hex_color: str) -> RGBColor:
    h = hex_color.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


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


def export_activities_to_docx(
    activities: list[dict[str, Any]],
    output_path: str | Path,
    metadata: dict[str, Any],
) -> Path:
    """Genera un informe Word (.docx) horizontal con logo, enlaces cortos y pie de página limpio."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(9.5)
    normal_style.font.color.rgb = TEXT_RGB

    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Cm(29.7)
    section.page_height = Cm(21.0)
    section.left_margin = Cm(1.5)
    section.right_margin = Cm(1.5)
    section.top_margin = Cm(1.4)
    section.bottom_margin = Cm(1.4)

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

    theme_hex_full = normalize_hex_color(metadata.get("report_color"), f"#{NAVY_HEX}")
    theme_hex = theme_hex_full.lstrip("#")
    theme_rgb = _hex_to_rgb(theme_hex_full)

    _configure_footer(section)

    # 1. Encabezado institucional con logo opcional en la esquina derecha
    banner = doc.add_table(rows=1, cols=2 if has_logo else 1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    banner.autofit = False
    _set_no_borders(banner)

    if has_logo:
        banner.columns[0].width = Cm(21.7)
        banner.columns[1].width = Cm(5.0)
        title_cell = banner.cell(0, 0)
        logo_cell = banner.cell(0, 1)
        title_cell.width = Cm(21.7)
        logo_cell.width = Cm(5.0)
        _set_cell_shading(logo_cell, theme_hex)
        _set_cell_margins(logo_cell, top=110, bottom=110, left=100, right=160)
        logo_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p_logo = logo_cell.paragraphs[0]
        p_logo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_logo.paragraph_format.space_after = Pt(0)
        try:
            with PILImage.open(org_logo_path) as im:
                w_px, h_px = im.size
            max_w_cm, max_h_cm = 4.2, 1.8
            ratio = w_px / max(1, h_px)
            target_h = min(max_h_cm, max_w_cm / max(0.1, ratio))
            p_logo.add_run().add_picture(str(org_logo_path), height=Cm(target_h))
        except Exception:
            pass
    else:
        banner.columns[0].width = Cm(26.7)
        title_cell = banner.cell(0, 0)
        title_cell.width = Cm(26.7)

    title_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    _set_cell_shading(title_cell, theme_hex)
    _set_cell_margins(title_cell, top=150, bottom=150, left=220, right=160)

    org_name = (metadata.get("org_name") or "").strip()
    if org_name:
        p_org = title_cell.paragraphs[0]
        p_org.paragraph_format.space_after = Pt(2)
        r_org = p_org.add_run(org_name.upper())
        r_org.font.name = "Calibri"
        r_org.font.size = Pt(9.5)
        r_org.font.bold = True
        r_org.font.color.rgb = SKY_LIGHT_RGB
        p_title = title_cell.add_paragraph()
    else:
        p_title = title_cell.paragraphs[0]

    p_title.paragraph_format.space_after = Pt(0)
    r_title = p_title.add_run(report_title)
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(17.5)
    r_title.font.bold = True
    r_title.font.color.rgb = WHITE_RGB

    # Ficha de metadatos (sin "Nombre de Informe", ya presente en el encabezado)
    meta_rows = [
        ("Nombre de proyecto", project_name),
        ("Responsable de informe", author_name),
        ("Cargo de responsable", author_role),
        ("Mes o meses reportados", reported_months),
        ("Fecha de reporte", report_date),
        ("Año", report_year),
    ]
    meta_table = doc.add_table(rows=len(meta_rows), cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    _set_table_borders(meta_table, BORDER_HEX, "4")

    meta_widths = [Cm(6.0), Cm(20.7)]
    for r_idx, (label, val) in enumerate(meta_rows):
        row = meta_table.rows[r_idx]
        _set_row_cant_split(row)
        c_lbl, c_val = row.cells[0], row.cells[1]
        c_lbl.width, c_val.width = meta_widths[0], meta_widths[1]
        c_lbl.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        c_val.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(c_lbl, ALT_ROW_HEX)
        _set_cell_shading(c_val, WHITE_HEX)
        _set_cell_margins(c_lbl, top=60, bottom=60, left=110, right=100)
        _set_cell_margins(c_val, top=60, bottom=60, left=110, right=100)

        p_l = c_lbl.paragraphs[0]
        p_l.paragraph_format.space_after = Pt(0)
        r_l = p_l.add_run(f"{label}:")
        r_l.font.name = "Calibri"
        r_l.font.size = Pt(9.5)
        r_l.font.bold = True
        r_l.font.color.rgb = theme_rgb

        p_v = c_val.paragraphs[0]
        p_v.paragraph_format.space_after = Pt(0)
        r_v = p_v.add_run(str(val))
        r_v.font.name = "Calibri"
        r_v.font.size = Pt(9.5)
        r_v.font.color.rgb = TEXT_RGB

    # Detectar si todas las actividades pertenecen a un solo proyecto
    distinct_projects = {a.get("project_id") for a in activities if a.get("project_id") is not None}
    show_project_per_row = len(distinct_projects) > 1

    # 2. Detalle de Actividades
    _add_section_heading(doc, "1. Detalle de Actividades", theme_rgb)

    detail_widths = [Cm(2.5), Cm(9.8), Cm(5.0), Cm(4.8), Cm(4.6)]
    detail_headers = ["Fecha", "Actividad", "Categoría", "Indicador", "Evidencia"]

    table = doc.add_table(rows=len(activities) + 1, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table, BORDER_HEX, "4")

    header_row = table.rows[0]
    _set_row_repeat_header(header_row)
    _set_row_cant_split(header_row)
    for c_idx, label in enumerate(detail_headers):
        cell = header_row.cells[c_idx]
        cell.width = detail_widths[c_idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, theme_hex)
        _set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(label)
        r.font.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = WHITE_RGB

    for idx, act in enumerate(activities, start=1):
        row = table.rows[idx]
        _set_row_cant_split(row)
        fill = ALT_ROW_HEX if idx % 2 == 0 else WHITE_HEX

        # Col 0: Fecha
        c_date = row.cells[0]
        c_date.width = detail_widths[0]
        c_date.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_shading(c_date, fill)
        _set_cell_margins(c_date, top=80, bottom=80, left=80, right=80)
        p_date = c_date.paragraphs[0]
        p_date.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_date.paragraph_format.space_after = Pt(0)
        r_date = p_date.add_run(iso_to_display_date(act.get("activity_date", "")))
        r_date.font.size = Pt(9.0)
        r_date.font.bold = True
        r_date.font.color.rgb = NAVY_RGB

        # Col 1: Actividad (omite proyecto/carpeta si el informe es de un solo proyecto)
        c_act = row.cells[1]
        c_act.width = detail_widths[1]
        c_act.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_shading(c_act, fill)
        _set_cell_margins(c_act, top=80, bottom=80, left=100, right=100)
        p_act = c_act.paragraphs[0]
        notes = (act.get("notes") or "").strip()
        p_act.paragraph_format.space_after = Pt(2 if (show_project_per_row or notes) else 0)
        r_act = p_act.add_run(act.get("title", ""))
        r_act.font.size = Pt(9.2)
        r_act.font.bold = True
        r_act.font.color.rgb = TEXT_RGB

        if show_project_per_row:
            proj_name = act.get("project_name", "")
            if proj_name:
                p_proj = c_act.add_paragraph()
                p_proj.paragraph_format.space_after = Pt(1 if notes else 0)
                r_proj = p_proj.add_run(f"Proyecto: {proj_name}")
                r_proj.font.size = Pt(8.2)
                r_proj.font.color.rgb = MUTED_RGB

        if notes:
            p_notes = c_act.add_paragraph()
            p_notes.paragraph_format.space_after = Pt(0)
            r_notes = p_notes.add_run(notes)
            r_notes.font.size = Pt(8.3)
            r_notes.font.italic = True
            r_notes.font.color.rgb = MUTED_RGB

        # Col 2: Categoría
        c_cat = row.cells[2]
        c_cat.width = detail_widths[2]
        c_cat.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_shading(c_cat, fill)
        _set_cell_margins(c_cat, top=80, bottom=80, left=100, right=100)
        p_cat = c_cat.paragraphs[0]
        p_cat.paragraph_format.space_after = Pt(0)
        r_cat = p_cat.add_run(act.get("category_name", ""))
        r_cat.font.size = Pt(9.0)
        r_cat.font.color.rgb = TEXT_RGB

        # Col 3: Indicador
        c_ind = row.cells[3]
        c_ind.width = detail_widths[3]
        c_ind.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_shading(c_ind, fill)
        _set_cell_margins(c_ind, top=80, bottom=80, left=100, right=100)
        p_ind = c_ind.paragraphs[0]
        p_ind.paragraph_format.space_after = Pt(0)
        r_ind = p_ind.add_run((act.get("indicator") or "—").strip() or "—")
        r_ind.font.size = Pt(9.0)
        r_ind.font.color.rgb = TEXT_RGB

        # Col 4: Evidencia(s) con texto corto clicable
        c_ev = row.cells[4]
        c_ev.width = detail_widths[4]
        c_ev.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_shading(c_ev, fill)
        _set_cell_margins(c_ev, top=80, bottom=80, left=100, right=100)

        ev_list = _get_activity_evidences(act)
        if not ev_list:
            p_ev = c_ev.paragraphs[0]
            p_ev.paragraph_format.space_after = Pt(0)
            r_ev = p_ev.add_run("—")
            r_ev.font.size = Pt(9.0)
            r_ev.font.color.rgb = MUTED_RGB
        else:
            for e_idx, ev in enumerate(ev_list):
                p_ev = c_ev.paragraphs[0] if e_idx == 0 else c_ev.add_paragraph()
                p_ev.paragraph_format.space_after = Pt(2 if e_idx < len(ev_list) - 1 else 0)
                target = build_hyperlink_target(ev["url"])
                label = _evidence_link_text(ev, len(ev_list))
                _add_hyperlink(p_ev, target, label, font_size_pt=8.8)

    # 3. Resumen Ejecutivo
    kpis = metadata.get("kpis") or {}
    total_count = int(kpis.get("total", len(activities)))
    project_count = int(kpis.get("project_count", 0))
    by_category = kpis.get("by_category", [])

    _add_section_heading(doc, "2. Resumen Ejecutivo", theme_rgb)

    p_summary = doc.add_paragraph()
    p_summary.paragraph_format.space_after = Pt(6)
    r_sum_1 = p_summary.add_run("Total de actividades reportadas: ")
    r_sum_1.font.bold = True
    r_sum_1.font.color.rgb = theme_rgb
    p_summary.add_run(f"{total_count}   |   ")

    r_sum_2 = p_summary.add_run("Proyectos incluidos: ")
    r_sum_2.font.bold = True
    r_sum_2.font.color.rgb = theme_rgb
    p_summary.add_run(f"{project_count}")

    if by_category:
        cat_table = doc.add_table(rows=len(by_category) + 2, cols=3)
        cat_table.alignment = WD_TABLE_ALIGNMENT.LEFT
        cat_table.autofit = False
        _set_table_borders(cat_table, BORDER_HEX, "4")

        cat_widths = [Cm(14.5), Cm(3.2), Cm(3.3)]
        cat_headers = ["Categoría / Tipo de actividad", "Cantidad", "Porcentaje"]

        hdr_row = cat_table.rows[0]
        _set_row_repeat_header(hdr_row)
        _set_row_cant_split(hdr_row)
        for c_idx, text in enumerate(cat_headers):
            cell = hdr_row.cells[c_idx]
            cell.width = cat_widths[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_shading(cell, theme_hex)
            _set_cell_margins(cell, top=80, bottom=80, left=110, right=110)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(text)
            r.font.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = WHITE_RGB

        for idx, item in enumerate(by_category, start=1):
            row = cat_table.rows[idx]
            _set_row_cant_split(row)
            fill = ALT_ROW_HEX if idx % 2 == 0 else WHITE_HEX
            values = [item["category"], str(item["count"]), f"{item['percentage']:.1f}%"]
            for c_idx, val in enumerate(values):
                cell = row.cells[c_idx]
                cell.width = cat_widths[c_idx]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                _set_cell_shading(cell, fill)
                _set_cell_margins(cell, top=65, bottom=65, left=110, right=110)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(val)
                r.font.size = Pt(9.0)
                r.font.color.rgb = TEXT_RGB

        total_row = cat_table.rows[-1]
        _set_row_cant_split(total_row)
        for c_idx, val in enumerate(["Total", str(total_count), "100.0%"]):
            cell = total_row.cells[c_idx]
            cell.width = cat_widths[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_shading(cell, "E2E8F0")
            _set_cell_margins(cell, top=75, bottom=75, left=110, right=110)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val)
            r.font.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = theme_rgb

    # 4. Bloque de firma del responsable al final del informe
    if include_signature:
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_before = Pt(22)
        spacer.paragraph_format.space_after = Pt(4)

        sig_table = doc.add_table(rows=1, cols=1)
        sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        sig_table.autofit = False
        _set_no_borders(sig_table)
        sig_cell = sig_table.cell(0, 0)
        sig_cell.width = Cm(10.0)
        _set_row_cant_split(sig_table.rows[0])

        if has_sig and sig_path is not None:
            p_img = sig_cell.paragraphs[0]
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_after = Pt(2)
            try:
                with PILImage.open(sig_path) as im:
                    w_px, h_px = im.size
                max_w_cm, max_h_cm = 5.5, 2.0
                ratio = w_px / max(1, h_px)
                target_h = min(max_h_cm, max_w_cm / max(0.1, ratio))
                p_img.add_run().add_picture(str(sig_path), height=Cm(target_h))
            except Exception:
                pass
            p_line = sig_cell.add_paragraph()
        else:
            p_line = sig_cell.paragraphs[0]

        p_line.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_line.paragraph_format.space_after = Pt(2)
        r_line = p_line.add_run("________________________________________")
        r_line.font.size = Pt(9.0)
        r_line.font.color.rgb = MUTED_RGB

        p_name = sig_cell.add_paragraph()
        p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_name.paragraph_format.space_after = Pt(1)
        r_name = p_name.add_run(author_name)
        r_name.font.bold = True
        r_name.font.size = Pt(10.5)
        r_name.font.color.rgb = theme_rgb

        if author_role and author_role != "—":
            p_role = sig_cell.add_paragraph()
            p_role.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_role.paragraph_format.space_after = Pt(0)
            r_role = p_role.add_run(author_role)
            r_role.font.size = Pt(9.5)
            r_role.font.color.rgb = MUTED_RGB

    doc.save(str(dest))
    return dest
