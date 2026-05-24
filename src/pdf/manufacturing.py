from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
from functools import partial

from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle, Flowable, KeepTogether
)

from src.pdf.base import (
    CONTENT_W, L_MARGIN, R_MARGIN, B_MARGIN, T_MARGIN,
    BRAND_DARK, WHITE, LIGHT_GRAY, MID_GRAY, DARK_GRAY,
    header_footer, colored_header_table,
)
from src.llm.chain import ManufacturingData


def parse_markdown_table(lines: list[str]) -> tuple[list[list[str]], int]:
    rows = []
    consumed = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            # Check if it's a separator row (contains only dashes, pipes, spaces, colons)
            if re.match(r"^\|[\s\-\:\+\|]*\|$", stripped):
                consumed += 1
                continue
            cells = [c.strip() for c in stripped.split("|")]
            if len(cells) >= 2:
                cells = cells[1:-1]
            rows.append(cells)
            consumed += 1
        else:
            break
    return rows, consumed


def parse_markdown_to_flowables(text: str, body_style, head_style, list_style, cell_style) -> list[Flowable]:
    # Preprocess markdown bold/italic into HTML tags for ReportLab Paragraph compatibility
    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.*?)\*", r"<i>\1</i>", text)

    flowables = []
    lines = text.split("\n")
    i = 0
    n = len(lines)

    table_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_DARK),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, MID_GRAY),
        ("BOX", (0, 0), (-1, -1), 0.5, MID_GRAY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GRAY]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ])

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 1. Detect Markdown Table
        if stripped.startswith("|") and stripped.endswith("|"):
            table_lines = []
            while i < n and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_lines.append(lines[i])
                i += 1

            raw_rows, _ = parse_markdown_table(table_lines)
            if raw_rows:
                formatted_rows = []
                for row_idx, row in enumerate(raw_rows):
                    formatted_row = []
                    for col in row:
                        if row_idx == 0:
                            formatted_row.append(Paragraph(f"<b>{col}</b>", ParagraphStyle("th", parent=cell_style, fontName="Helvetica-Bold", textColor=WHITE)))
                        else:
                            formatted_row.append(Paragraph(col, cell_style))
                    formatted_rows.append(formatted_row)

                num_cols = len(raw_rows[0])
                headers_str = "".join(raw_rows[0]).lower()

                if "component" in headers_str and "material" in headers_str:
                    col_widths = [32 * mm, 65 * mm, 33 * mm, 20 * mm, 14 * mm, 16 * mm]
                elif "seam" in headers_str or "stitch" in headers_str:
                    col_widths = [50 * mm, 40 * mm, 25 * mm, 65 * mm]
                elif "checkpoint" in headers_str or "tolerance" in headers_str:
                    col_widths = [10 * mm, 40 * mm, 35 * mm, 25 * mm, 70 * mm]
                else:
                    col_widths = [CONTENT_W / num_cols] * num_cols

                if len(col_widths) != num_cols:
                    col_widths = [CONTENT_W / num_cols] * num_cols

                table = Table(formatted_rows, colWidths=col_widths)
                table.setStyle(table_style)
                flowables.append(table)
                flowables.append(Spacer(1, 3 * mm))
            continue

        # 2. Detect headers (lines starting with # or ##)
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            level = len(stripped) - len(stripped.lstrip("#"))
            f_size = head_style.fontSize + (4 - level) if level < 3 else head_style.fontSize
            h_style = ParagraphStyle("h_sub", parent=head_style, fontSize=f_size)
            flowables.append(Paragraph(title, h_style))
            flowables.append(HRFlowable(width="100%", thickness=0.35, color=MID_GRAY, spaceAfter=2*mm))
            i += 1
            continue

        # 3. Detect numbered list items
        match = re.match(r"^(\d+)([\.\)])\s+(.*)", stripped)
        if match:
            num = match.group(1)
            content = match.group(3)
            bullet_table = Table(
                [[Paragraph(f"<b>{num}.</b>", list_style), Paragraph(content, body_style)]],
                colWidths=[8 * mm, CONTENT_W - 8 * mm],
            )
            bullet_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            flowables.append(bullet_table)
            i += 1
            continue

        # 4. Detect bullet list items
        bullet_match = re.match(r"^([\-\*])\s+(.*)", stripped)
        if bullet_match:
            content = bullet_match.group(2)
            if content.startswith("[ ]") or content.startswith("[x]"):
                box_char = "[ ]" if content.startswith("[ ]") else "[x]"
                content = content[3:].strip()
                bullet_table = Table(
                    [[Paragraph(f"<b>{box_char}</b>", list_style), Paragraph(content, body_style)]],
                    colWidths=[8 * mm, CONTENT_W - 8 * mm],
                )
            else:
                bullet_table = Table(
                    [[Paragraph("&bull;", list_style), Paragraph(content, body_style)]],
                    colWidths=[6 * mm, CONTENT_W - 6 * mm],
                )
            bullet_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            flowables.append(bullet_table)
            i += 1
            continue

        # 5. Default: render as regular paragraph
        flowables.append(Paragraph(stripped, body_style))
        flowables.append(Spacer(1, 1 * mm))
        i += 1

    return flowables


def group_flowables(flowables: list[Flowable]) -> list[Flowable]:
    def is_heading(f: Flowable) -> bool:
        return (isinstance(f, Paragraph) and 
                (f.style.name.startswith("h_") or f.style.name == "head"))

    def is_content(f: Flowable) -> bool:
        return (isinstance(f, (Paragraph, Table)) and not is_heading(f))

    grouped = []
    i = 0
    n = len(flowables)
    while i < n:
        # 1. Heading + HRFlowable + Content (e.g. Table or Paragraph list item)
        if (i + 2 < n and 
            is_heading(flowables[i]) and 
            isinstance(flowables[i+1], HRFlowable) and 
            is_content(flowables[i+2])):
            
            grouped.append(KeepTogether([flowables[i], flowables[i+1], flowables[i+2]]))
            i += 3
        # 2. Heading + Content
        elif (i + 1 < n and 
              is_heading(flowables[i]) and 
              is_content(flowables[i+1])):
            
            grouped.append(KeepTogether([flowables[i], flowables[i+1]]))
            i += 2
        # 3. Data Table on its own (keep multi-row tables together)
        elif isinstance(flowables[i], Table):
            num_rows = len(flowables[i]._cellvalues) if hasattr(flowables[i], "_cellvalues") else 1
            if num_rows > 1:
                grouped.append(KeepTogether([flowables[i]]))
            else:
                grouped.append(flowables[i])
            i += 1
        else:
            grouped.append(flowables[i])
            i += 1
    return grouped


def build_manufacturing_pdf(data: ManufacturingData, model_name: str, date: str, out_path: Path) -> Path:
    doc = SimpleDocTemplate(
        str(out_path), pagesize=A4,
        leftMargin=L_MARGIN, rightMargin=R_MARGIN,
        topMargin=T_MARGIN + 4*mm, bottomMargin=B_MARGIN,
    )
    on_page = partial(header_footer, model_name=model_name, run_date=date)

    body  = ParagraphStyle("body", fontName="Helvetica", fontSize=7.7, leading=9.4, spaceAfter=0)
    head  = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=9.2, spaceBefore=4, spaceAfter=2, textColor=BRAND_DARK)
    note  = ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=7, leading=9, textColor=MID_GRAY)
    list_s = ParagraphStyle("list", fontName="Helvetica-Bold", fontSize=7.7, leading=9.4, textColor=BRAND_DARK)
    cell  = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=9.2, textColor=BRAND_DARK)

    story = []
    story.append(colored_header_table("MANUFACTURING SPECIFICATIONS"))
    story.append(Spacer(1, 3*mm))

    if data.grounded:
        intro = (
            f"Generated by LLM ({data.model_used}) grounded on extracted mesh data. "
            "Values marked [INFERRED] are model estimates — verify before production."
        )
    else:
        intro = (
            "Deterministic fallback generated from extracted components, material/color data, "
            "and mesh measurements. No factory-only details are assumed."
        )
    story.append(Paragraph(intro, note))

    story.append(Spacer(1, 2*mm))
    story.append(HRFlowable(width="100%", thickness=0.35, color=MID_GRAY))

    for section_title, text in [
        ("Material + Component Basis", data.bom_text),
        ("Construction Notes / Measurement Caveats / Assumptions", data.assembly_text),
        ("QA Checklist / Manual Review Required", data.qa_text),
    ]:
        story.append(Spacer(1, 2*mm))
        story.append(Paragraph(section_title, head))
        story.append(HRFlowable(width="100%", thickness=0.3, color=MID_GRAY, spaceAfter=2*mm))

        flowables = parse_markdown_to_flowables(text, body, head, list_s, cell)
        story.extend(flowables)

    story = group_flowables(story)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"  Built: {out_path.name}")
    return out_path
