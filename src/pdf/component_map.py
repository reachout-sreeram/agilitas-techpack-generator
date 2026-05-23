from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from functools import partial

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Flowable, Table, TableStyle, Image as RLImage,
)
from reportlab.lib.utils import ImageReader

from src.pdf.materials import MaterialRow
from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY, DARK_GRAY,
    header_footer, colored_header_table, HDR_STYLE,
)


@dataclass
class ComponentMapData:
    model_name: str
    date: str
    rows: list[MaterialRow] = field(default_factory=list)
    side_render_path: Optional[Path] = None
    top_render_path: Optional[Path] = None


class ComponentMapView(Flowable):
    def __init__(self, image_path: Optional[Path], width: float, height: float) -> None:
        super().__init__()
        self.image_path = image_path
        self.width = width
        self.height = height

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def _badge(self, c, idx: int, label: str, x: float, y: float, align: str = "left") -> None:
        c.setFillColor(BRAND_DARK)
        c.circle(x, y, 3.1 * mm, fill=1, stroke=0)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(x, y - 2, str(idx))
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.45)
        if align == "left":
            c.line(x + 3.1 * mm, y, x + 17 * mm, y)
            text_x = x + 18 * mm
        else:
            c.line(x - 3.1 * mm, y, x - 17 * mm, y)
            text_x = x - 18 * mm - c.stringWidth(label, "Helvetica", 6.8)
        c.setFillColor(DARK_GRAY)
        c.setFont("Helvetica", 6.8)
        c.drawString(text_x, y - 2, label)

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setFillColor(colors.HexColor("#f8f8f6"))
        c.rect(0, 0, self.width, self.height, fill=1, stroke=0)
        c.setStrokeColor(MID_GRAY)
        c.rect(0, 0, self.width, self.height, fill=0, stroke=1)
        if self.image_path and self.image_path.exists():
            reader = ImageReader(str(self.image_path))
            raw_w, raw_h = reader.getSize()
            scale = min((self.width - 22 * mm) / raw_w, (self.height - 16 * mm) / raw_h)
            img_w, img_h = raw_w * scale, raw_h * scale
            img_x = (self.width - img_w) / 2
            img_y = (self.height - img_h) / 2
            c.drawImage(reader, img_x, img_y, img_w, img_h, mask="auto")
        else:
            img_x, img_y, img_w, img_h = 10 * mm, 8 * mm, self.width - 20 * mm, self.height - 16 * mm
        points = [
            (1, "Upper", img_x + img_w * 0.56, img_y + img_h * 0.50, "left"),
            (2, "Vamp / Quarter", img_x + img_w * 0.38, img_y + img_h * 0.47, "right"),
            (3, "Tongue", img_x + img_w * 0.51, img_y + img_h * 0.68, "left"),
            (4, "Eyestay / Overlay", img_x + img_w * 0.43, img_y + img_h * 0.60, "right"),
            (5, "Midsole", img_x + img_w * 0.55, img_y + img_h * 0.34, "left"),
            (6, "Outsole", img_x + img_w * 0.58, img_y + img_h * 0.26, "left"),
            (7, "Heel Counter", img_x + img_w * 0.76, img_y + img_h * 0.47, "left"),
        ]
        for args in points:
            self._badge(c, *args)
        c.restoreState()


def _row_for(rows: list[MaterialRow], names: tuple[str, ...]) -> MaterialRow | None:
    lowered = [(row.component.lower(), row) for row in rows]
    for needle in names:
        for component, row in lowered:
            if needle in component:
                return row
    return None


def build_component_map_pdf(data: ComponentMapData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4 * mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=6.4, leading=7.4)
    story = []
    story.append(colored_header_table("COMPONENT MAP + MATERIAL BASIS"))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        "Component zones are deterministic mesh/position heuristics paired with UV texture samples. Use as automated extraction evidence, not final pattern segmentation.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=DARK_GRAY),
    ))
    story.append(Spacer(1, 3 * mm))
    story.append(ComponentMapView(data.side_render_path or data.top_render_path, CONTENT_W, 68 * mm))
    story.append(Spacer(1, 3 * mm))

    mapped = [
        ("1", "Upper", ("upper",), "Primary upper shell"),
        ("2", "Vamp / Quarter", ("vamp", "quarter"), "Forefoot/side panels"),
        ("3", "Tongue", ("tongue",), "Instep cover"),
        ("4", "Eyestay / Overlay", ("eyestay", "overlay", "toe cap"), "Lace reinforcement"),
        ("5", "Midsole", ("midsole",), "Cushioning carrier"),
        ("6", "Outsole", ("outsole",), "Ground contact"),
        ("7", "Heel Counter", ("heel counter",), "Rear reinforcement"),
    ]
    rows = [["ID", "Component", "Extraction Preview", "Inferred Material", "Confidence"]]
    for item_id, label, needles, note in mapped:
        row = _row_for(data.rows, needles)
        if row and row.swatch_path and row.swatch_path.exists():
            preview = RLImage(str(row.swatch_path), width=10 * mm, height=10 * mm, kind="proportional")
        else:
            preview = Paragraph("No crop", body)
        material = row.composition if row else "Not detected"
        confidence = row.confidence.title() if row else "Low"
        rows.append([
            item_id,
            Paragraph(f"<b>{label}</b><br/><font size='7'>{note}</font>", body),
            preview,
            Paragraph(material, body),
            confidence,
        ])
    table = Table(rows, colWidths=[9 * mm, 48 * mm, 23 * mm, 66 * mm, 24 * mm], repeatRows=1)
    table.setStyle(TableStyle(HDR_STYLE + [
        ("FONTSIZE", (0, 0), (-1, -1), 6.6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (2, 1), (2, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(table)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
