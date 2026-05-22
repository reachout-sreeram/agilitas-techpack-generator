from __future__ import annotations
from pathlib import Path

from pypdf import PdfWriter, PdfReader


def merge_pdfs(pdf_paths: list[Path], out_path: Path) -> Path:
    writer = PdfWriter()
    for p in pdf_paths:
        reader = PdfReader(str(p))
        for page in reader.pages:
            writer.add_page(page)
    with open(out_path, "wb") as f:
        writer.write(f)
    total_pages = sum(len(PdfReader(str(p)).pages) for p in pdf_paths)
    print(f"  Merged: {out_path.name} ({len(pdf_paths)} PDFs, {total_pages} pages)")
    return out_path
