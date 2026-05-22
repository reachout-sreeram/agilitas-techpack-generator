from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from functools import partial

from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image as RLImage,
    Table, TableStyle,
)

from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY,
    MATERIALS_COLS, HDR_STYLE,
    header_footer, colored_header_table,
)


@dataclass
class MaterialRow:
    component: str
    swatch_path: Optional[Path]
    composition: str
    pantone: str
    hex_color: str
    confidence: str = "inferred"


@dataclass
class MaterialsData:
    model_name: str
    date: str
    rows: list[MaterialRow] = field(default_factory=list)


def build_materials_pdf(data: MaterialsData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=8.5)
    story = []

    story.append(colored_header_table("MATERIALS"))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(
        "(*) Pantone matches are approximate. Verify with physical swatch before production.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=BRAND_DARK),
    ))
    story.append(Spacer(1, 3*mm))

    hdr = [["", "Description", "Composition", "Color"]]
    table_rows = hdr[:]
    for row in data.rows:
        swatch_w = MATERIALS_COLS[0] - 2*mm
        if row.swatch_path and row.swatch_path.exists():
            swatch = RLImage(str(row.swatch_path), width=swatch_w, height=swatch_w, kind="proportional")
        else:
            swatch = Paragraph("■", ParagraphStyle("sw", fontName="Helvetica", fontSize=20,
                               textColor=BRAND_DARK))
        color_info = Paragraph(
            f"<b>{row.pantone}</b><br/><font size='7'>{row.hex_color}</font>"
            + (f"<br/><font size='7' color='#c0392b'>[{row.confidence}]</font>" if row.confidence == "inferred" else ""),
            body,
        )
        table_rows.append([swatch, row.component, row.composition, color_info])

    t = Table(table_rows, colWidths=MATERIALS_COLS)
    t.setStyle(TableStyle(HDR_STYLE + [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN",  (0, 0), (0,  -1), "CENTER"),
    ]))
    story.append(t)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
