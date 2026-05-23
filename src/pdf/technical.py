from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from functools import partial
import math

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Flowable,
)
from reportlab.lib.utils import ImageReader

from src.geometry.dimensions import Dimensions
from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, BRAND_RED, WHITE, LIGHT_GRAY, MID_GRAY, DARK_GRAY,
    header_footer, colored_header_table,
)


@dataclass
class TechnicalDrawingData:
    model_name: str
    date: str
    dims: Dimensions
    side_render_path: Optional[Path] = None
    top_render_path: Optional[Path] = None
    bottom_render_path: Optional[Path] = None


def _value(dims: Dimensions, name: str) -> str:
    for spec in dims.measurements:
        if spec.name == name:
            return f"{spec.name}: {spec.display_value} mm" if spec.value_mm else f"{spec.name}: Not detected"
    return f"{name}: Not detected"


class DimensionedImage(Flowable):
    def __init__(
        self,
        image_path: Optional[Path],
        title: str,
        view: str,
        dims: Dimensions,
        width: float,
        height: float,
    ) -> None:
        super().__init__()
        self.image_path = image_path
        self.title = title
        self.view = view
        self.dims = dims
        self.width = width
        self.height = height

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def _label(self, c, label: str, x: float, y: float, anchor: str = "center") -> None:
        c.setFont("Helvetica-Bold", 6.4)
        text_w = c.stringWidth(label, "Helvetica-Bold", 6.4)
        pad = 1.2 * mm
        if anchor == "left":
            tx = x
        elif anchor == "right":
            tx = x - text_w
        else:
            tx = x - text_w / 2
        c.setFillColor(colors.Color(1, 1, 1, alpha=0.82))
        c.rect(tx - pad, y - 1.6 * mm, text_w + 2 * pad, 3.8 * mm, fill=1, stroke=0)
        c.setFillColor(BRAND_DARK)
        c.drawString(tx, y, label)

    def _draw_arrow(
        self,
        c,
        x1,
        y1,
        x2,
        y2,
        label: str,
        label_offset: float = 4 * mm,
        label_xy: tuple[float, float] | None = None,
        label_anchor: str = "center",
    ) -> None:
        c.setStrokeColor(BRAND_RED)
        c.setFillColor(BRAND_RED)
        c.setLineWidth(0.7)
        c.line(x1, y1, x2, y2)
        ang = math.atan2(y2 - y1, x2 - x1)
        for x, y, direction in ((x1, y1, ang + math.pi), (x2, y2, ang)):
            a1 = direction + math.radians(155)
            a2 = direction - math.radians(155)
            size = 3.0 * mm
            c.line(x, y, x + math.cos(a1) * size, y + math.sin(a1) * size)
            c.line(x, y, x + math.cos(a2) * size, y + math.sin(a2) * size)

        if label_xy:
            self._label(c, label, label_xy[0], label_xy[1], label_anchor)
        else:
            lx = (x1 + x2) / 2
            ly = (y1 + y2) / 2 + label_offset
            self._label(c, label, lx, ly, "center")

    def _extension(self, c, x1, y1, x2, y2) -> None:
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.4)
        c.line(x1, y1, x2, y2)

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setFillColor(LIGHT_GRAY)
        c.rect(0, 0, self.width, self.height, fill=1, stroke=0)
        c.setStrokeColor(MID_GRAY)
        c.rect(0, 0, self.width, self.height, fill=0, stroke=1)

        c.setFillColor(BRAND_DARK)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(4 * mm, self.height - 6 * mm, self.title)

        pad_x = 14 * mm
        pad_y = 12 * mm
        title_gap = 5 * mm
        ix, iy = pad_x, pad_y
        iw, ih = self.width - 2 * pad_x, self.height - pad_y - 10 * mm - title_gap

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
            c.setFillColor(DARK_GRAY)
            c.setFont("Helvetica", 8)
            c.drawCentredString(img_x + draw_w / 2, img_y + draw_h / 2, "[ render missing ]")

        # Dotted visual bounds. These are view framing bounds, not CAD-derived edges.
        bx0, by0 = img_x + draw_w * 0.12, img_y + draw_h * 0.24
        bx1, by1 = img_x + draw_w * 0.88, img_y + draw_h * 0.76
        if self.view == "top":
            by0, by1 = img_y + draw_h * 0.18, img_y + draw_h * 0.82
        c.setDash(1.5, 2.0)
        c.setStrokeColor(DARK_GRAY)
        c.setLineWidth(0.4)
        c.rect(bx0, by0, bx1 - bx0, by1 - by0, fill=0, stroke=1)
        c.setDash()

        if self.view == "side":
            dim_y = by0 - 7 * mm
            self._extension(c, bx0, by0, bx0, dim_y + 2 * mm)
            self._extension(c, bx1, by0, bx1, dim_y + 2 * mm)
            self._draw_arrow(c, bx0, dim_y, bx1, dim_y, _value(self.dims, "Full length"), 3 * mm)

            dim_x = bx1 + 8 * mm
            self._extension(c, bx1, by0, dim_x - 2 * mm, by0)
            self._extension(c, bx1, by1, dim_x - 2 * mm, by1)
            self._draw_arrow(
                c, dim_x, by0, dim_x, by1, _value(self.dims, "Overall height"), 0,
                (dim_x + 5 * mm, (by0 + by1) / 2), "left",
            )

            heel_x0 = bx0 + (bx1 - bx0) * 0.04
            heel_x1 = bx0 + (bx1 - bx0) * 0.20
            heel_y1 = by0 + (by1 - by0) * 0.48
            self._extension(c, heel_x0, by0, heel_x1, by0)
            self._extension(c, heel_x0, heel_y1, heel_x1, heel_y1)
            self._draw_arrow(
                c, heel_x0, by0, heel_x0, heel_y1, _value(self.dims, "Heel height"), 0,
                (heel_x0 - 3 * mm, (by0 + heel_y1) / 2), "right",
            )
        elif self.view == "top":
            dim_y = by0 - 7 * mm
            self._extension(c, bx0, by0, bx0, dim_y + 2 * mm)
            self._extension(c, bx1, by0, bx1, dim_y + 2 * mm)
            self._draw_arrow(c, bx0, dim_y, bx1, dim_y, _value(self.dims, "Full length"), 3 * mm)

            dim_x = bx1 + 8 * mm
            self._extension(c, bx1, by0, dim_x - 2 * mm, by0)
            self._extension(c, bx1, by1, dim_x - 2 * mm, by1)
            self._draw_arrow(
                c, dim_x, by0, dim_x, by1, _value(self.dims, "Overall width"), 0,
                (dim_x + 5 * mm, (by0 + by1) / 2), "left",
            )

            ff_x = bx0 + (bx1 - bx0) * 0.70
            fw0 = by0 + (by1 - by0) * 0.18
            fw1 = by1 - (by1 - by0) * 0.18
            self._draw_arrow(
                c, ff_x, fw0, ff_x, fw1, _value(self.dims, "Forefoot width"), 0,
                (ff_x - 4 * mm, (fw0 + fw1) / 2), "right",
            )
        else:
            mid_y = (by0 + by1) / 2
            self._draw_arrow(c, bx0, mid_y, bx1, mid_y, _value(self.dims, "Overall width"), 3 * mm)
            c.setFillColor(DARK_GRAY)
            c.setFont("Helvetica", 7)
            c.drawString(4 * mm, 5 * mm, "Outsole/traction reference view. Verify tread depth from physical sample.")

        c.restoreState()


def build_technical_pdf(data: TechnicalDrawingData, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4 * mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=data.model_name, run_date=data.date)
    story = []
    story.append(colored_header_table("TECHNICAL DRAWING + DIMENSION CALLOUTS"))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(
        "Dimension values are derived from mesh geometry. Overlay positions are view callouts for factory review, not CAD edge tracing.",
        ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7.5, textColor=DARK_GRAY),
    ))
    story.append(Spacer(1, 3 * mm))

    story.append(DimensionedImage(data.side_render_path, "Side elevation", "side", data.dims, CONTENT_W, 72 * mm))
    story.append(Spacer(1, 4 * mm))
    story.append(DimensionedImage(data.top_render_path, "Top plan", "top", data.dims, CONTENT_W, 72 * mm))
    story.append(Spacer(1, 4 * mm))
    story.append(DimensionedImage(data.bottom_render_path, "Outsole reference", "bottom", data.dims, CONTENT_W, 58 * mm))

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
