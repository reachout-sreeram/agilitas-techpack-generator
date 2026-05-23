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
    rgb: tuple[int, int, int] | None = None
    source_clue: str = ""
    finish_hint: str = ""
    texture_hint: str = ""
    confidence: str = "low"
    detection_method: str = "inferred"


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

    story.append(colored_header_table("BOM + MATERIALS"))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(
        "(*) Pantone matches are approximate. Verify with physical swatch before production.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=BRAND_DARK),
    ))
    story.append(Spacer(1, 3*mm))

    hdr = [["Swatch", "Component / Source", "Inferred Material", "Color / Finish", "Confidence / Method"]]
    table_rows = hdr[:]
    for row in data.rows:
        swatch_w = 15*mm
        if row.swatch_path and row.swatch_path.exists():
            swatch = RLImage(str(row.swatch_path), width=swatch_w, height=swatch_w, kind="proportional")
        else:
            swatch = Paragraph("■", ParagraphStyle("sw", fontName="Helvetica", fontSize=20,
                               textColor=BRAND_DARK))
        rgb_text = f"RGB {row.rgb}" if row.rgb else ""
        color_info = Paragraph(
            f"<b>{row.pantone}</b><br/><font size='7'>{row.hex_color} {rgb_text}</font>"
            + (f"<br/><font size='7'>{row.finish_hint}</font>" if row.finish_hint else "")
            + (f"<br/><font size='7'>{row.texture_hint}</font>" if row.texture_hint else ""),
            body,
        )
        source = Paragraph(f"<b>{row.component}</b><br/><font size='7'>mesh clue: {row.source_clue or 'zone heuristic'}</font>", body)
        method = Paragraph(f"<b>{row.confidence}</b><br/><font size='7'>{row.detection_method}</font>", body)
        table_rows.append([swatch, source, row.composition, color_info, method])

    t = Table(table_rows, colWidths=[18*mm, 35*mm, 38*mm, 43*mm, 36*mm], repeatRows=1)
    t.setStyle(TableStyle(HDR_STYLE + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN",  (0, 0), (0,  -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.2),
    ]))
    story.append(t)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
