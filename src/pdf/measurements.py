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
    MEASUREMENTS_COLS, HDR_STYLE,
    header_footer, colored_header_table,
)
from src.geometry.dimensions import Dimensions


@dataclass
class MeasurementsData:
    model_name: str
    date: str
    dims: Optional[Dimensions] = None
    side_render_path: Optional[Path] = None
    top_render_path: Optional[Path] = None


def build_measurements_pdf(data: MeasurementsData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    story = []

    story.append(colored_header_table("MEASUREMENTS"))
    story.append(Spacer(1, 3*mm))

    # Drawing images
    draw_w = (CONTENT_W - 4*mm) / 2
    draw_h = 100*mm

    def img_or_ph(path, label):
        if path and path.exists():
            return RLImage(str(path), width=draw_w, height=draw_h, kind="proportional")
        return Paragraph(f"[ {label} ]", ParagraphStyle(
            "ph", fontName="Helvetica", fontSize=8, textColor=MID_GRAY))

    drawings = Table(
        [[Paragraph("<b>Side view (PBR Render)</b>", ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=9)),
          Paragraph("<b>Top view (PBR Render)</b>",  ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=9))],
         [img_or_ph(data.side_render_path, "Side elevation"),
          img_or_ph(data.top_render_path,  "Top view")]],
        colWidths=[draw_w + 2*mm, draw_w + 2*mm],
    )
    drawings.setStyle(TableStyle([
        ("ALIGN",   (0, 0), (-1, -1), "CENTER"),
        ("BOX",     (0, 0), (-1, -1), 0.5, MID_GRAY),
        ("INNERGRID",(0,0), (-1,-1), 0.3, MID_GRAY),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT_GRAY),
        ("TOPPADDING",    (0,0),(-1,-1), 4),
        ("BOTTOMPADDING", (0,0),(-1,-1), 4),
    ]))
    story.append(drawings)
    story.append(Spacer(1, 5*mm))

    # Dimensions table
    story.append(Paragraph("<b>All measurements are in mm</b>",
                           ParagraphStyle("note", fontName="Helvetica-Bold", fontSize=9)))
    story.append(Spacer(1, 2*mm))

    dims = data.dims
    rows = [["Measurement", "Value", "Tol.", "Confidence", "Method / Notes"]]
    if dims:
        for spec in dims.measurements:
            note = spec.method + (f"<br/><font size='7'>{spec.notes}</font>" if spec.notes else "")
            rows.append([
                spec.name,
                spec.display_value,
                f"±{spec.tolerance_mm:.0f}",
                spec.confidence,
                Paragraph(note, ParagraphStyle("mnote", fontName="Helvetica", fontSize=7.3, leading=9)),
            ])
    else:
        rows.append(["—", "—", "—", "—", "Data unavailable"])

    t = Table(rows, colWidths=[38*mm, 25*mm, 18*mm, 24*mm, 65*mm], repeatRows=1)
    t.setStyle(TableStyle(HDR_STYLE + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story.append(t)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
