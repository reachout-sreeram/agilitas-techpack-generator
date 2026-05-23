from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from functools import partial

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image as RLImage,
    Table, TableStyle, HRFlowable,
)

from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY,
    header_footer, colored_header_table, placeholder_box,
    HDR_STYLE,
)


@dataclass
class CoverData:
    model_name: str
    date: str
    source_file: str
    units: str = "mm"
    sample_size: str = "US 9 / EU 42.5"
    stage: str = "Design"
    render_paths: list[Path] = field(default_factory=list)
    sections: list[str] = field(default_factory=lambda: [
        "Summary  ·  P.1",
        "PBR Views  ·  P.2–3",
        "Materials  ·  P.4–5",
        "Measurements  ·  P.6–7",
        "Manufacturing Specs  ·  P.8–9",
    ])


def build_cover_pdf(data: CoverData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9, textColor=BRAND_DARK)
    story = []

    story.append(colored_header_table(f"TECHNICAL PACK  ·  {data.model_name}"))
    story.append(Spacer(1, 4*mm))

    # Two-column layout: renders left, index+style right
    img_w = 95 * mm
    img_h = 58 * mm

    img_cells = []
    if data.render_paths:
        for rp in data.render_paths[:2]:
            if rp and rp.exists():
                img_cells.append([RLImage(str(rp), width=img_w, height=img_h, kind="proportional")])
            else:
                img_cells.append([Paragraph(f"[ Missing Render: {rp.name if rp else 'None'} ]", ParagraphStyle(
                    "ph", fontName="Helvetica", fontSize=8, textColor=MID_GRAY))])
    else:
        img_cells.append([Paragraph("[ Render 1 ]", ParagraphStyle("ph", fontName="Helvetica", fontSize=8, textColor=MID_GRAY))])
        img_cells.append([Paragraph("[ Render 2 ]", ParagraphStyle("ph", fontName="Helvetica", fontSize=8, textColor=MID_GRAY))])

    img_table = Table(img_cells, colWidths=[img_w])
    img_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4*mm),
    ]))
    img_cell = img_table

    index_rows = [[Paragraph("<b>Page Index</b>", body), ""]]
    for s in data.sections:
        parts = s.split("·")
        left_text = parts[0].strip()
        right_text = parts[1].strip() if len(parts) > 1 else ""
        index_rows.append([Paragraph(left_text, body), right_text])

    index_table = Table(index_rows, colWidths=[55*mm, 18*mm])
    index_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, MID_GRAY),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    style_rows = [
        [Paragraph("<b>Style Info</b>", body), ""],
        ["Units:", data.units],
        ["Sample Size:", data.sample_size],
        ["Stage:", data.stage],
        ["Source:", data.source_file],
        ["Date:", data.date],
    ]
    style_table = Table(style_rows, colWidths=[28*mm, 45*mm])
    style_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, MID_GRAY),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    right_col = Table(
        [[index_table], [Spacer(1, 6*mm)], [style_table]],
        colWidths=[73*mm],
    )

    main = Table([[img_cell, right_col]], colWidths=[97*mm, 73*mm])
    main.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4*mm),
    ]))
    story.append(main)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
