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

    def _draw_callout(self, c, idx: int, tx: float, ty: float, bx: float, by: float) -> None:
        r = 3.1 * mm
        # 1. Target dot on shoe
        c.setFillColor(BRAND_DARK)
        c.circle(tx, ty, 0.9 * mm, fill=1, stroke=0)

        # 2. Connection line
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.45)
        bx_edge = bx - r if bx > tx else bx + r
        c.line(tx, ty, bx_edge, by)

        # 3. Badge circle outside shoe
        c.setFillColor(BRAND_DARK)
        c.circle(bx, by, r, fill=1, stroke=0)

        # 4. Badge text (number)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(bx, by - 2.1, str(idx))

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
            scale = min((self.width - 32 * mm) / raw_w, (self.height - 16 * mm) / raw_h)
            img_w, img_h = raw_w * scale, raw_h * scale
            img_x = (self.width - img_w) / 2
            img_y = (self.height - img_h) / 2
            c.drawImage(reader, img_x, img_y, img_w, img_h, mask="auto")
        else:
            img_x, img_y, img_w, img_h = 16 * mm, 8 * mm, self.width - 32 * mm, self.height - 16 * mm

        # Margin badge X positions
        left_x = 12 * mm
        right_x = self.width - 12 * mm

        # Points: (idx, tx, ty, bx, by)
        points = [
            (1, img_x + img_w * 0.56, img_y + img_h * 0.50, right_x, img_y + img_h * 0.56), # Upper
            (2, img_x + img_w * 0.38, img_y + img_h * 0.47, left_x,  img_y + img_h * 0.42), # Vamp / Quarter
            (3, img_x + img_w * 0.51, img_y + img_h * 0.68, right_x, img_y + img_h * 0.72), # Tongue
            (4, img_x + img_w * 0.43, img_y + img_h * 0.60, left_x,  img_y + img_h * 0.62), # Eyestay / Overlay
            (5, img_x + img_w * 0.55, img_y + img_h * 0.34, right_x, img_y + img_h * 0.30), # Midsole
            (6, img_x + img_w * 0.58, img_y + img_h * 0.26, right_x, img_y + img_h * 0.16), # Outsole
            (7, img_x + img_w * 0.76, img_y + img_h * 0.47, right_x, img_y + img_h * 0.43), # Heel Counter
        ]

        for args in points:
            self._draw_callout(c, *args)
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
