from __future__ import annotations
from pathlib import Path
from io import BytesIO

from pypdf import PdfWriter, PdfReader
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import mm


def merge_pdfs(pdf_paths: list[Path], out_path: Path) -> Path:
    writer = PdfWriter()
    pages = []
    for p in pdf_paths:
        reader = PdfReader(str(p))
        for page in reader.pages:
            pages.append(page)
    total_pages = len(pages)
    for idx, page in enumerate(pages, start=1):
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        packet = BytesIO()
        c = canvas.Canvas(packet, pagesize=(width, height))
        c.setFillColor(colors.white)
        c.rect(width - 42 * mm, 6 * mm, 30 * mm, 8 * mm, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#888888"))
        c.setFont("Helvetica", 7)
        c.drawRightString(width - 20 * mm, 10 * mm, f"Page {idx} of {total_pages}")
        c.save()
        packet.seek(0)
        overlay = PdfReader(packet).pages[0]
        page.merge_page(overlay)
        writer.add_page(page)
    with open(out_path, "wb") as f:
        writer.write(f)
    print(f"  Merged: {out_path.name} ({len(pdf_paths)} PDFs, {total_pages} pages)")
    return out_path
