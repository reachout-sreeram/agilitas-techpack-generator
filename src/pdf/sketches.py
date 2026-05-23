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
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY, BRAND_RED, DARK_GRAY,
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


def _labeled_image(path: Optional[Path], label: str, w: float, h: float):
    label_style = ParagraphStyle("view_label", fontName="Helvetica-Bold", fontSize=7.5, alignment=1, textColor=BRAND_DARK)
    t = Table(
        [[_img_or_placeholder(path, w, h, label)], [Paragraph(label, label_style)]],
        colWidths=[w],
        rowHeights=[h, 6 * mm],
    )
    t.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return t


def build_sketches_pdf(data: SketchesData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    story = []

    # --- Page 1: Intentional render overview ---
    story.append(colored_header_table("MULTI-VIEW RENDER SHEET"))
    story.append(Spacer(1, 3*mm))

    hero_path = data.render_paths[0] if data.render_paths else data.side_render_path
    hero = _labeled_image(hero_path, "3/4 Perspective", CONTENT_W, 96 * mm)
    story.append(hero)
    story.append(Spacer(1, 3 * mm))

    img_w = (CONTENT_W - 6*mm) / 3
    img_h = 53*mm
    path_by_name = {p.stem.replace("render_", ""): p for p in data.render_paths}

    views_table = Table(
        [[
            _labeled_image(path_by_name.get("lateral", data.side_render_path), "Lateral", img_w, img_h),
            _labeled_image(path_by_name.get("medial"), "Medial", img_w, img_h),
            _labeled_image(path_by_name.get("top", data.top_render_path), "Top", img_w, img_h),
        ],
        [
            _labeled_image(path_by_name.get("front"), "Front", img_w, img_h),
            _labeled_image(path_by_name.get("rear"), "Back / Heel", img_w, img_h),
            _labeled_image(path_by_name.get("bottom"), "Outsole", img_w, img_h),
        ]],
        colWidths=[img_w + 2*mm] * 3,
    )
    views_table.setStyle(TableStyle([
        ("ALIGN",   (0, 0), (-1, -1), "CENTER"),
        ("VALIGN",  (0, 0), (-1, -1), "MIDDLE"),
        ("GRID",    (0, 0), (-1, -1), 0.25, MID_GRAY),
        ("TOPPADDING",    (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(views_table)

    from reportlab.platypus import PageBreak
    story.append(PageBreak())

    # --- Page 2: Detail and extraction context ---
    story.append(colored_header_table("RENDER DETAILS + EXTRACTION CONTEXT"))
    story.append(Spacer(1, 3*mm))

    large_w = (CONTENT_W - 4 * mm) / 2
    detail_w = (CONTENT_W - 8 * mm) / 3
    rows = [
        [
            _labeled_image(path_by_name.get("lateral", data.side_render_path), "Material Detail: Lateral Upper", large_w, 86 * mm),
            _labeled_image(path_by_name.get("bottom"), "Outsole Traction Reference", large_w, 86 * mm),
        ],
        [
            _labeled_image(path_by_name.get("front"), "Toe / Vamp Detail", detail_w, 56 * mm),
            _labeled_image(path_by_name.get("rear"), "Heel Counter Detail", detail_w, 56 * mm),
            Table(
                [[Paragraph("<b>Automated Extraction Basis</b>", ParagraphStyle("meta_h", fontName="Helvetica-Bold", fontSize=8, textColor=BRAND_DARK))],
                 [Paragraph("Render views are generated from the source GLB. Measurement, component, BOM and colorway pages use mesh bounds, deterministic component zones, UV texture sampling and PBR material factors.", ParagraphStyle("meta", fontName="Helvetica", fontSize=7.3, leading=10, textColor=DARK_GRAY))]],
                colWidths=[detail_w],
                rowHeights=[10 * mm, 46 * mm],
            ),
        ],
    ]
    # Use a separate three-column row to avoid empty grid cells.
    story.append(Table([rows[0]], colWidths=[large_w + 2 * mm, large_w + 2 * mm]))
    story.append(Spacer(1, 3 * mm))
    story.append(Table([rows[1]], colWidths=[detail_w + 2 * mm] * 3))

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
