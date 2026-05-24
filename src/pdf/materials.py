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
    accent_hex: str | None = None
    accent_pantone: str | None = None
    accent_pct: float | None = None


@dataclass
class MaterialsData:
    model_name: str
    date: str
    rows: list[MaterialRow] = field(default_factory=list)


def _composition_text(material: str) -> str:
    m = material.lower()
    if m == "rubber":
        return "Abrasion rubber compound"
    if m == "eva foam":
        return "Compression-molded foam carrier"
    if m == "mesh textile":
        return "Polyester mesh textile"
    if m == "synthetic leather/suede":
        return "PU synthetic leather / suede"
    if m == "tpu reinforcement":
        return "TPU reinforcement film/overlay"
    if m == "lining textile":
        return "Soft polyester collar lining"
    if m == "lace textile":
        return "Polyester braided shoelaces"
    if m == "foam padding":
        return "Collar/tongue open cell foam padding"
    if m == "metal hardware":
        return "Metal hardware, plating TBD"
    return "Synthetic/textile composition to verify"


def _finish_text(row: MaterialRow) -> str:
    finish = row.finish_hint or "finish TBD"
    texture = "raised texture activity" if "normal map" in row.texture_hint.lower() else row.texture_hint
    return f"{finish}<br/><font size='6'>{texture}</font>" if texture else finish


def build_materials_pdf(data: MaterialsData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=6.5, leading=7.8)
    story = []

    story.append(colored_header_table("BOM + MATERIALS"))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(
        "(*) Pantone matches are approximate. Verify with physical swatch before production.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=BRAND_DARK),
    ))
    story.append(Spacer(1, 3*mm))

    hdr = [["Preview", "Component", "Material / Composition", "Finish", "Color", "Confidence / Method"]]
    table_rows = hdr[:]
    for row in data.rows:
        swatch_w = 10*mm
        if row.swatch_path and row.swatch_path.exists():
            swatch = RLImage(str(row.swatch_path), width=swatch_w, height=swatch_w, kind="proportional")
        else:
            swatch = Paragraph("■", ParagraphStyle("sw", fontName="Helvetica", fontSize=20,
                               textColor=BRAND_DARK))
        rgb_text = f"RGB {row.rgb}" if row.rgb else ""
        accent_text = ""
        if row.accent_hex and row.accent_pantone:
            accent_text = f"<br/><font size='6' color='#FF6600'><b>Accent: {row.accent_pantone}</b> ({row.accent_hex}, {row.accent_pct:.0f}%)</font>"
        color_info = Paragraph(
            f"<b>{row.pantone}</b><br/><font size='7'>{row.hex_color}</font><br/><font size='7'>{rgb_text}</font>{accent_text}",
            body,
        )
        source = Paragraph(f"<b>{row.component}</b><br/><font size='7'>mesh clue: {row.source_clue or 'zone heuristic'}</font>", body)
        material = Paragraph(f"<b>{row.composition}</b><br/><font size='7'>{_composition_text(row.composition)}</font>", body)
        finish = Paragraph(_finish_text(row), body)
        method = Paragraph(f"<b>{row.confidence.title()}</b><br/><font size='6'>Zone + UV + PBR</font>", body)
        table_rows.append([swatch, source, material, finish, color_info, method])

    t = Table(table_rows, colWidths=[17*mm, 30*mm, 43*mm, 29*mm, 31*mm, 20*mm], repeatRows=1)
    t.setStyle(TableStyle(HDR_STYLE + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN",  (0, 0), (0,  -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 6.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
