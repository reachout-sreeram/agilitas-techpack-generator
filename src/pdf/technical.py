from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from functools import partial
import math

from PIL import Image, ImageEnhance
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Flowable, Table, TableStyle,
)
from reportlab.lib.utils import ImageReader

from src.geometry.dimensions import Dimensions, MeasurementSpec
from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, BRAND_RED, WHITE, LIGHT_GRAY, MID_GRAY, DARK_GRAY,
    header_footer, colored_header_table, HDR_STYLE,
)


@dataclass
class TechnicalDrawingData:
    model_name: str
    date: str
    dims: Dimensions
    side_render_path: Optional[Path] = None
    top_render_path: Optional[Path] = None
    bottom_render_path: Optional[Path] = None


def _spec(dims: Dimensions, name: str) -> MeasurementSpec | None:
    return next((item for item in dims.measurements if item.name == name), None)


def _prep_technical_image(path: Optional[Path], out_dir: Path) -> Optional[Path]:
    if not path or not path.exists():
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{path.stem}_technical.png"
    if out.exists() and out.stat().st_mtime >= path.stat().st_mtime:
        return out
    img = Image.open(path).convert("RGBA")
    gray = ImageEnhance.Contrast(img.convert("L")).enhance(0.82)
    rgb = Image.merge("RGB", (gray, gray, gray))
    rgb = ImageEnhance.Brightness(rgb).enhance(1.08)
    alpha = img.getchannel("A")
    rgba = Image.merge("RGBA", (*rgb.split(), alpha))
    rgba.save(out)
    return out


class NumberedDimensionView(Flowable):
    def __init__(
        self,
        image_path: Optional[Path],
        title: str,
        view: str,
        width: float,
        height: float,
    ) -> None:
        super().__init__()
        self.image_path = image_path
        self.title = title
        self.view = view
        self.width = width
        self.height = height

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def _id_badge(self, c, label: str, x: float, y: float) -> None:
        r = 3.3 * mm
        c.setFillColor(BRAND_DARK)
        c.circle(x, y, r, fill=1, stroke=0)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(x, y - 2.1, label)

    def _dimension(self, c, x1, y1, x2, y2, badge: str, badge_dx=0, badge_dy=0) -> None:
        c.setStrokeColor(BRAND_RED)
        c.setFillColor(BRAND_RED)
        c.setLineWidth(0.9)
        c.line(x1, y1, x2, y2)
        angle = math.atan2(y2 - y1, x2 - x1)
        cap = 2.2 * mm
        for x, y, direction in ((x1, y1, angle + math.pi), (x2, y2, angle)):
            left = direction + math.radians(90)
            right = direction - math.radians(90)
            c.line(x + math.cos(left) * cap, y + math.sin(left) * cap, x + math.cos(right) * cap, y + math.sin(right) * cap)
        self._id_badge(c, badge, (x1 + x2) / 2 + badge_dx, (y1 + y2) / 2 + badge_dy)

    def _extension(self, c, x1, y1, x2, y2) -> None:
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.45)
        c.line(x1, y1, x2, y2)

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setFillColor(colors.HexColor("#f8f8f6"))
        c.rect(0, 0, self.width, self.height, fill=1, stroke=0)
        c.setStrokeColor(MID_GRAY)
        c.rect(0, 0, self.width, self.height, fill=0, stroke=1)
        c.setFillColor(BRAND_DARK)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(4 * mm, self.height - 6 * mm, self.title)

        pad_x = 10 * mm
        pad_y = 10 * mm
        ix, iy = pad_x, pad_y
        iw, ih = self.width - 2 * pad_x, self.height - 18 * mm

        if self.image_path and self.image_path.exists():
            reader = ImageReader(str(self.image_path))
            raw_w, raw_h = reader.getSize()
            scale = min(iw / raw_w, ih / raw_h)
            draw_w, draw_h = raw_w * scale, raw_h * scale
            img_x = ix + (iw - draw_w) / 2
            img_y = iy + (ih - draw_h) / 2
            c.drawImage(reader, img_x, img_y, draw_w, draw_h, mask="auto")
        else:
            img_x, img_y, draw_w, draw_h = ix, iy, iw, ih
            c.setFillColor(WHITE)
            c.rect(img_x, img_y, draw_w, draw_h, fill=1, stroke=0)

        bx0, by0 = img_x + draw_w * 0.13, img_y + draw_h * 0.25
        bx1, by1 = img_x + draw_w * 0.87, img_y + draw_h * 0.76
        if self.view == "top":
            by0, by1 = img_y + draw_h * 0.17, img_y + draw_h * 0.83
        c.setDash(1.2, 2.0)
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.45)
        c.rect(bx0, by0, bx1 - bx0, by1 - by0, fill=0, stroke=1)
        c.setDash()

        if self.view == "side":
            y = by0 - 7 * mm
            self._extension(c, bx0, by0, bx0, y + 2 * mm)
            self._extension(c, bx1, by0, bx1, y + 2 * mm)
            self._dimension(c, bx0, y, bx1, y, "1", 0, -6 * mm)

            x = bx1 + 8 * mm
            self._extension(c, bx1, by0, x - 2 * mm, by0)
            self._extension(c, bx1, by1, x - 2 * mm, by1)
            self._dimension(c, x, by0, x, by1, "2", 7 * mm, 0)

            hx = bx0 - 8 * mm
            hy1 = by0 + (by1 - by0) * 0.48
            self._extension(c, bx0, by0, hx - 2 * mm, by0)
            self._extension(c, bx0, hy1, hx - 2 * mm, hy1)
            self._dimension(c, hx, by0, hx, hy1, "3", -7 * mm, 0)
        elif self.view == "top":
            y = by0 - 7 * mm
            self._extension(c, bx0, by0, bx0, y + 2 * mm)
            self._extension(c, bx1, by0, bx1, y + 2 * mm)
            self._dimension(c, bx0, y, bx1, y, "4", 0, -6 * mm)

            x = bx1 + 8 * mm
            self._extension(c, bx1, by0, x - 2 * mm, by0)
            self._extension(c, bx1, by1, x - 2 * mm, by1)
            self._dimension(c, x, by0, x, by1, "5", 7 * mm, 0)

            x_dim = bx0 - 8 * mm
            fx = bx0 + (bx1 - bx0) * 0.70
            fw0 = by0 + (by1 - by0) * 0.18
            fw1 = by1 - (by1 - by0) * 0.18
            self._extension(c, fx, fw0, x_dim - 2 * mm, fw0)
            self._extension(c, fx, fw1, x_dim - 2 * mm, fw1)
            self._dimension(c, x_dim, fw0, x_dim, fw1, "6", -7 * mm, 0)
        else:
            y_dim = by0 - 8 * mm
            self._extension(c, bx0, by0, bx0, y_dim + 2 * mm)
            self._extension(c, bx1, by0, bx1, y_dim + 2 * mm)
            self._dimension(c, bx0, y_dim, bx1, y_dim, "7", 0, -6 * mm)

        c.restoreState()


def _measurement_rows(dims: Dimensions) -> list[list]:
    defs = [
        ("1", "Full length", "Full Length"),
        ("2", "Overall height", "Overall Height"),
        ("3", "Heel height", "Heel Height"),
        ("4", "Full length", "Top View Length"),
        ("5", "Overall width", "Overall Width"),
        ("6", "Forefoot width", "Forefoot Width"),
        ("7", "Overall width", "Outsole / Sole Width"),
        ("8", "Heel width", "Heel Width"),
        ("9", "Sole thickness", "Sole Thickness"),
        ("10", "Collar opening", "Collar Opening Width"),
    ]
    rows = [["ID", "Measurement", "Value", "Method", "Confidence"]]
    for item_id, key, label in defs:
        spec = _spec(dims, key)
        if spec:
            rows.append([item_id, label, spec.display_value, spec.method, spec.confidence.title()])
    return rows


def build_technical_pdf(data: TechnicalDrawingData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4 * mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    tech_dir = out_path.parent / "_technical_views"
    side = _prep_technical_image(data.side_render_path, tech_dir)
    top = _prep_technical_image(data.top_render_path, tech_dir)
    bottom = _prep_technical_image(data.bottom_render_path, tech_dir)

    story = []
    story.append(colored_header_table("MEASUREMENT CALLOUT SPECIFICATION"))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        "Measurements derived from exterior mesh geometry and not validated against internal last dimensions.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=DARK_GRAY),
    ))
    story.append(Spacer(1, 3 * mm))

    view_w = (CONTENT_W - 5 * mm) / 2
    top_row = Table(
        [[
            NumberedDimensionView(side, "Side elevation", "side", view_w, 71 * mm),
            NumberedDimensionView(top, "Top plan", "top", view_w, 71 * mm),
        ]],
        colWidths=[view_w, view_w],
    )
    top_row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(top_row)
    story.append(Spacer(1, 3 * mm))
    story.append(NumberedDimensionView(bottom, "Outsole reference", "bottom", CONTENT_W, 47 * mm))
    story.append(Spacer(1, 3 * mm))

    table = Table(_measurement_rows(data.dims), colWidths=[10 * mm, 36 * mm, 22 * mm, 78 * mm, 24 * mm], repeatRows=1)
    table.setStyle(TableStyle(HDR_STYLE + [
        ("FONTSIZE", (0, 0), (-1, -1), 7.1),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
    ]))
    story.append(table)
    story.append(Spacer(1, 2 * mm))
    legend = Table(
        [[
            Paragraph("<b>Confidence Legend</b>", ParagraphStyle("l0", fontName="Helvetica-Bold", fontSize=7.5)),
            Paragraph("High: robust exterior extent", ParagraphStyle("l1", fontName="Helvetica", fontSize=7)),
            Paragraph("Medium: section/slice heuristic", ParagraphStyle("l2", fontName="Helvetica", fontSize=7)),
            Paragraph("Low: not reliably detected", ParagraphStyle("l3", fontName="Helvetica", fontSize=7)),
        ]],
        colWidths=[38 * mm, 43 * mm, 48 * mm, 41 * mm],
    )
    legend.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GRAY),
        ("BOX", (0, 0), (-1, -1), 0.3, MID_GRAY),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(legend)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
