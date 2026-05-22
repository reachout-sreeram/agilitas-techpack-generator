from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4

PAGE_W, PAGE_H = A4
L_MARGIN = R_MARGIN = 20 * mm
T_MARGIN = 14 * mm
B_MARGIN = 18 * mm
CONTENT_W = PAGE_W - L_MARGIN - R_MARGIN
CONTENT_H = PAGE_H - T_MARGIN - B_MARGIN

BRAND_DARK  = colors.HexColor("#1a1a2e")
BRAND_RED   = colors.HexColor("#c0392b")
WHITE       = colors.white
LIGHT_GRAY  = colors.HexColor("#f5f5f5")
MID_GRAY    = colors.HexColor("#cccccc")
DARK_GRAY   = colors.HexColor("#555555")

MATERIALS_COLS       = [20*mm, 50*mm, 65*mm, 35*mm]
MEASUREMENTS_COLS    = [55*mm, 30*mm, 20*mm, 20*mm, 45*mm]
MANUFACTURING_COLS   = [40*mm, 45*mm, 30*mm, 25*mm, 30*mm]

# Table style helpers
HDR_STYLE = [
    ("BACKGROUND",    (0, 0), (-1, 0), BRAND_DARK),
    ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
    ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
    ("FONTSIZE",      (0, 0), (-1, -1), 9),
    ("ROWBACKGROUNDS",(0, 1), (-1, -1), [LIGHT_GRAY, WHITE]),
    ("GRID",          (0, 0), (-1, -1), 0.3, MID_GRAY),
    ("TOPPADDING",    (0, 0), (-1, -1), 5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
]


def header_footer(canvas_obj, doc, model_name: str, run_date: str) -> None:
    canvas_obj.saveState()
    # Header bar
    canvas_obj.setFillColor(BRAND_DARK)
    canvas_obj.rect(0, PAGE_H - T_MARGIN, PAGE_W, T_MARGIN, fill=1, stroke=0)
    canvas_obj.setFillColor(WHITE)
    canvas_obj.setFont("Helvetica-Bold", 8)
    canvas_obj.drawString(L_MARGIN, PAGE_H - T_MARGIN + 4*mm, "Stage: Design")
    canvas_obj.drawRightString(PAGE_W - R_MARGIN, PAGE_H - T_MARGIN + 4*mm, model_name)
    # Footer
    canvas_obj.setFillColor(colors.HexColor("#888888"))
    canvas_obj.setFont("Helvetica", 7)
    canvas_obj.drawString(L_MARGIN, 10*mm, f"Confidential Information. All rights reserved.")
    canvas_obj.drawCentredString(PAGE_W / 2, 10*mm, run_date)
    canvas_obj.drawRightString(PAGE_W - R_MARGIN, 10*mm, f"Page {doc.page}")
    canvas_obj.restoreState()


def placeholder_box(canvas_obj, x: float, y: float, w: float, h: float, label: str) -> None:
    canvas_obj.saveState()
    canvas_obj.setStrokeColor(MID_GRAY)
    canvas_obj.setFillColor(LIGHT_GRAY)
    canvas_obj.rect(x, y, w, h, fill=1)
    canvas_obj.setFillColor(DARK_GRAY)
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawCentredString(x + w / 2, y + h / 2, f"[ {label} ]")
    canvas_obj.restoreState()


def colored_header_table(text: str):
    from reportlab.platypus import Table, TableStyle, Paragraph
    from reportlab.lib.styles import ParagraphStyle
    style = ParagraphStyle("hdr", fontName="Helvetica-Bold", fontSize=12, textColor=WHITE)
    t = Table([[Paragraph(text, style)]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), BRAND_DARK),
        ("TOPPADDING",    (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
    ]))
    return t
