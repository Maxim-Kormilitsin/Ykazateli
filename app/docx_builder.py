from __future__ import annotations

import io
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from app.models import PageFormat, SheetConfig
from app.renderer import render_sheet_png_bytes


PAGE_SPECS = {
    "A3": {
        "width_mm": 420.0,
        "height_mm": 297.0,
        "margin_mm": 10.0,
        "img_width_mm": 398.0,
        "paper_code": "8",  # DMPAPER_A3
    },
    "A4": {
        "width_mm": 297.0,
        "height_mm": 210.0,
        "margin_mm": 10.0,
        "img_width_mm": 275.0,
        "paper_code": "9",  # DMPAPER_A4
    },
}


def build_docx_bytes(sheets: list[SheetConfig], fmt: PageFormat) -> bytes:
    """Builds a .docx file containing all sheets matching fmt with exact A3 or A4 landscape scaling."""
    filtered = [s for s in sheets if s.format == fmt]
    if not filtered:
        raise ValueError(f"Нет листов формата {fmt} для генерации.")

    spec = PAGE_SPECS[fmt]
    doc = Document()

    # Configure section page dimensions and paper size code
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Mm(spec["width_mm"])
    section.page_height = Mm(spec["height_mm"])
    section.top_margin = Mm(spec["margin_mm"])
    section.bottom_margin = Mm(spec["margin_mm"])
    section.left_margin = Mm(spec["margin_mm"])
    section.right_margin = Mm(spec["margin_mm"])
    section.header_distance = Mm(0)
    section.footer_distance = Mm(0)

    pg_sz = section._sectPr.find(qn("w:pgSz"))
    if pg_sz is not None:
        pg_sz.set(qn("w:code"), spec["paper_code"])

    # Clean default Normal style spacing so Word never pushes images onto extra pages
    normal_style = doc.styles["Normal"]
    normal_style.paragraph_format.space_before = Pt(0)
    normal_style.paragraph_format.space_after = Pt(0)
    normal_style.paragraph_format.line_spacing = 1.0

    for idx, sheet in enumerate(filtered):
        png_bytes = render_sheet_png_bytes(sheet, mode="print")
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        if idx > 0:
            p.paragraph_format.page_break_before = True

        run = p.add_run()
        run.add_picture(io.BytesIO(png_bytes), width=Mm(spec["img_width_mm"]))

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
