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
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY, BRAND_RED,
    header_footer, colored_header_table, placeholder_box,
)


@dataclass
class CalloutPoint:
    number: int
    label: str
    # Relative position in the image (0–1 fractions)
    img_x: float
    img_y: float


@dataclass
class SketchesData:
    model_name: str
    date: str
    side_render_path: Optional[Path] = None
    top_render_path: Optional[Path] = None
    render_paths: list[Path] = field(default_factory=list)
    side_callouts: list[CalloutPoint] = field(default_factory=lambda: [
        CalloutPoint(1, "Full length",        0.5,  0.95),
        CalloutPoint(2, "Height",             0.95, 0.5),
        CalloutPoint(3, "Sole width (rear)",  0.05, 0.88),
        CalloutPoint(4, "Sole width (front)", 0.85, 0.75),
        CalloutPoint(5, "Collar opening",     0.1,  0.5),
        CalloutPoint(6, "Opening to toe",     0.5,  0.6),
    ])
    component_leaders: list[dict] = field(default_factory=lambda: [
        {"label": "Outsole",      "img_x": 0.5,  "img_y": 0.92, "side": "right"},
        {"label": "Midsole",      "img_x": 0.5,  "img_y": 0.82, "side": "right"},
        {"label": "Vamp",         "img_x": 0.65, "img_y": 0.55, "side": "right"},
        {"label": "Quarter",      "img_x": 0.2,  "img_y": 0.55, "side": "left"},
        {"label": "Tongue",       "img_x": 0.5,  "img_y": 0.3,  "side": "right"},
        {"label": "Toe Cap",      "img_x": 0.88, "img_y": 0.6,  "side": "right"},
        {"label": "Collar",       "img_x": 0.1,  "img_y": 0.35, "side": "left"},
        {"label": "Heel Counter", "img_x": 0.05, "img_y": 0.65, "side": "left"},
    ])


def _img_or_placeholder(path: Optional[Path], w: float, h: float, label: str):
    if path and path.exists():
        return RLImage(str(path), width=w, height=h, kind="proportional")
    return Paragraph(f"[ {label} ]", ParagraphStyle(
        "ph", fontName="Helvetica", fontSize=8, textColor=MID_GRAY))


def build_sketches_pdf(data: SketchesData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    story = []

    # --- Page 1: Labeled callout drawings ---
    story.append(colored_header_table("PBR VIEWS — Overview"))
    story.append(Spacer(1, 3*mm))

    img_w = (CONTENT_W - 4*mm) / 2
    img_h = 130*mm

    side_img = _img_or_placeholder(data.side_render_path, img_w, img_h, "Side View")
    top_img  = _img_or_placeholder(data.top_render_path,  img_w, img_h, "Top View")

    views_table = Table(
        [[Paragraph("<b>Side view</b>", ParagraphStyle("hd", fontName="Helvetica-Bold", fontSize=9)),
          Paragraph("<b>Top view</b>",  ParagraphStyle("hd", fontName="Helvetica-Bold", fontSize=9))],
         [side_img, top_img]],
        colWidths=[img_w + 2*mm, img_w + 2*mm],
    )
    views_table.setStyle(TableStyle([
        ("ALIGN",   (0, 0), (-1, -1), "CENTER"),
        ("VALIGN",  (0, 0), (-1, -1), "TOP"),
        ("BOX",     (0, 0), (-1, -1), 0.5, MID_GRAY),
        ("INNERGRID",(0, 0), (-1, -1), 0.3, MID_GRAY),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT_GRAY),
    ]))
    story.append(views_table)

    # Callout legend below sketches
    story.append(Spacer(1, 4*mm))
    callout_rows = [["#", "Dimension Key", "#", "Dimension Key"]]
    callouts = data.side_callouts
    for i in range(0, len(callouts), 2):
        row = [str(callouts[i].number), callouts[i].label]
        if i + 1 < len(callouts):
            row += [str(callouts[i+1].number), callouts[i+1].label]
        else:
            row += ["", ""]
        callout_rows.append(row)

    callout_table = Table(callout_rows, colWidths=[8*mm, 77*mm, 8*mm, 77*mm])
    callout_table.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, 0), BRAND_DARK),
        ("TEXTCOLOR",    (0, 0), (-1, 0), WHITE),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, -1), 8.5),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [LIGHT_GRAY, WHITE]),
        ("GRID",         (0, 0), (-1, -1), 0.3, MID_GRAY),
        ("TOPPADDING",   (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 4),
    ]))
    story.append(callout_table)

    from reportlab.platypus import PageBreak
    story.append(PageBreak())

    # --- Page 2: Realistic renders grid ---
    story.append(colored_header_table("PBR VIEWS — Multi-View Grid"))
    story.append(Spacer(1, 3*mm))

    render_w = render_h = (CONTENT_W - 8*mm) / 3
    render_rows = []
    labels = ["3/4 Front", "Lateral", "Medial", "Front", "Rear", "Top", "Bottom"]
    for i in range(0, len(data.render_paths), 3):
        row = []
        for j in range(3):
            idx = i + j
            if idx < len(data.render_paths):
                cell = Table(
                    [[_img_or_placeholder(data.render_paths[idx], render_w, render_h, labels[idx])]],
                    colWidths=[render_w + 2*mm],
                )
            else:
                cell = Paragraph("", ParagraphStyle("empty"))
            row.append(cell)
        render_rows.append(row)

    if render_rows:
        renders_table = Table(render_rows, colWidths=[(render_w + 4*mm)] * 3)
        renders_table.setStyle(TableStyle([
            ("ALIGN",   (0, 0), (-1, -1), "CENTER"),
            ("VALIGN",  (0, 0), (-1, -1), "MIDDLE"),
            ("GRID",    (0, 0), (-1, -1), 0.3, MID_GRAY),
            ("TOPPADDING",    (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(renders_table)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
