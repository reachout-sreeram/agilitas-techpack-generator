from __future__ import annotations
import os
from dataclasses import dataclass
from time import perf_counter

from src.llm.prompts import (
    format_bom_prompt, format_assembly_prompt, format_qa_prompt, format_manufacturing_prompt
)


@dataclass
class ManufacturingData:
    bom_text: str
    assembly_text: str
    qa_text: str
    model_used: str
    grounded: bool


_PLACEHOLDER = "[API key required — set OPENROUTER_API_KEY to generate specifications]"


def _display_dim(value) -> str:
    if value is None or value == 0:
        return "Not detected"
    return f"{value} mm"


def _fallback_notes(model_name: str, component_list: list[str], dims: dict, colorway: dict[str, dict]) -> ManufacturingData:
    components = sorted(component_list)

    # 1. BOM Table
    bom_lines = [
        "## Material + Component Basis",
        "",
        "| Component | Material Spec | Color (Pantone) | Color (HEX) | Qty | Unit |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for comp in components:
        color = colorway.get(comp, {})
        material = color.get("material") or "material to verify"
        pantone = color.get("pantone", {}).get("name") if isinstance(color.get("pantone"), dict) else color.get("pantone")
        hex_color = color.get("hex", "not detected")

        comp_name = comp.replace('_', ' ').title()
        material_name = material.title() if material != "material to verify" else "Material to verify"
        pantone_name = pantone or "not available"
        qty = 1 if any(x in comp.lower() for x in ("outsole", "midsole", "tongue")) else 2
        unit = "pair" if any(x in comp.lower() for x in ("outsole", "midsole", "tongue")) else "pcs"

        bom_lines.append(f"| {comp_name} | {material_name} | {pantone_name} | {hex_color} | {qty} | {unit} |")

    # 2. Construction & Stitching
    assembly_lines = [
        "## Construction Notes",
        "- Preserve outsole, midsole, upper, tongue, eyestay/overlay, heel counter, and collar as separately reviewed component zones when present.",
        "- Treat outsole/tread zones as rubber-family parts unless factory material sheet proves otherwise.",
        "- Treat midsole/foam zones as EVA/foam-family parts unless density and compound are specified separately.",
        "- Treat upper/vamp/quarter/tongue zones as textile or synthetic textile-family parts based on mesh/PBR clues.",
        "- Reinforcement zones such as eyestay, toe cap, overlay, and heel counter require manual confirmation of TPU, synthetic leather, or laminate construction.",
        "",
        "## Measurement Caveats & Assumptions",
        f"- Full length: {_display_dim(dims.get('length_mm'))}",
        f"- Overall width: {_display_dim(dims.get('width_mm'))}",
        f"- Overall height: {_display_dim(dims.get('height_mm'))}",
        f"- Heel height: {_display_dim(dims.get('heel_height_mm'))}",
        f"- Sole thickness: {_display_dim(dims.get('sole_thickness_mm'))}",
        "- Values are mesh-derived and should be checked against last size, outsole mold, and physical sample before production release.",
        "- Source GLB exterior geometry is treated as the analyzed sample state.",
        "- Component names are deterministic zone labels, not supplier-confirmed pattern names.",
        "- PBR texture and material factors are used as visual clues only.",
        "",
        "## Stitching & SPI Specifications",
        "",
        "| Seam Location | Stitch Type | SPI | Thread Spec |",
        "| --- | --- | --- | --- |",
        "| Upper to Quarter | Lockstitch | 8 | Polyester 40s/2 |",
        "| Vamp to Toe Cap | Overlock | 10 | Polyester 40s/2 |",
        "| Eyestay to Upper | Double Stitch | 8 | Nylon 30s/2 |",
        "| Collar Stitching | Lockstitch | 10 | Polyester 50s/2 |",
        "| Heel Counter Joint | Reinforced Lockstitch | 7 | Nylon 20s/3 |",
    ]

    # 3. QA Checklist Table
    qa_lines = [
        "## QA Checklist",
        "",
        "| # | Checkpoint | Specification | Tolerance | Pass/Fail Method |",
        "| --- | --- | --- | --- | --- |",
        f"| 1 | Length measurement | {_display_dim(dims.get('length_mm'))} | ±2 mm | Caliper check |",
        f"| 2 | Width measurement | {_display_dim(dims.get('width_mm'))} | ±2 mm | Caliper check |",
        f"| 3 | Height measurement | {_display_dim(dims.get('height_mm'))} | ±3 mm | Caliper check |",
        f"| 4 | Heel height measurement | {_display_dim(dims.get('heel_height_mm'))} | ±3 mm | Caliper check |",
        f"| 5 | Sole thickness measurement | {_display_dim(dims.get('sole_thickness_mm'))} | ±2 mm | Caliper check |",
        "| 6 | Component composition | Confirm composition for each component | Exact Match | Material sheet review |",
        "| 7 | Pantone/RAL approximation | Confirm color matching under D65 light | ΔE < 1.5 | Spectrophotometer comparison |",
        "| 8 | Outsole bonding | Inspect outsole alignment & bonding line | Zero gaps | Visual and manual peel inspection |",
        "| 9 | Stitch quality | Inspect stitch count and alignment | No skipped stitches | Visual inspection |",
        "| 10 | Collar & lining | Review collar opening and internal lining | Clean assembly | Tactile and visual inspection |",
    ]

    return ManufacturingData(
        bom_text="\n".join(bom_lines),
        assembly_text="\n".join(assembly_lines),
        qa_text="\n".join(qa_lines),
        model_used="deterministic fallback",
        grounded=False,
    )


import re

def _clean_thinking(text: str) -> str:
    # Remove complete <think>...</think> blocks
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    # Remove any dangling </think> and anything before it
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    # Remove any dangling <think> and anything after it
    if "<think>" in text:
        text = text.split("<think>", 1)[0]
    return text.strip()


def _call(client, prompt: str, model: str, use_reasoning: bool) -> str:
    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 8192,
    }
    if use_reasoning:
        kwargs["extra_body"] = {"reasoning": {"enabled": True}}
    
    response = client.chat.completions.create(**kwargs)
    raw_content = response.choices[0].message.content or ""
    return _clean_thinking(raw_content)


def parse_sections(text: str) -> tuple[str, str, str]:
    lines = text.split("\n")
    bom_lines = []
    assembly_lines = []
    qa_lines = []

    current_section = 0  # 0: before/in BOM, 1: Assembly, 2: QA

    for line in lines:
        stripped = line.strip()
        # Look for level 2 headings: starts with "##" but not "###"
        if stripped.startswith("##") and not stripped.startswith("###"):
            lower_head = stripped.lower()
            if "material" in lower_head or "bom" in lower_head or "basis" in lower_head:
                current_section = 1
                continue
            elif "construction" in lower_head or "assembly" in lower_head or "stitching" in lower_head:
                current_section = 2
                continue
            elif "qa" in lower_head or "quality" in lower_head or "checklist" in lower_head or "assurance" in lower_head or "criteria" in lower_head:
                current_section = 3
                continue

        # Append line to the correct section
        if current_section == 1:
            bom_lines.append(line)
        elif current_section == 2:
            assembly_lines.append(line)
        elif current_section == 3:
            qa_lines.append(line)

    bom_text = "\n".join(bom_lines).strip()
    assembly_text = "\n".join(assembly_lines).strip()
    qa_text = "\n".join(qa_lines).strip()

    if not bom_text or not assembly_text or not qa_text:
        raise ValueError(
            f"Could not parse sections robustly. "
            f"BOM empty: {not bom_text}, Assembly empty: {not assembly_text}, QA empty: {not qa_text}"
        )

    return bom_text, assembly_text, qa_text


def run_chain(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> ManufacturingData:
    use_llm = os.environ.get("USE_LLM", "true").lower() in ("true", "1", "yes")
    api_key = os.environ.get("OPENROUTER_API_KEY")
    model = os.environ.get("OPENROUTER_MODEL", "deepseek/deepseek-v4-flash")
    use_reasoning = os.environ.get("OPENROUTER_REASONING", "false").lower() in ("true", "1", "yes")

    if not use_llm or not api_key:
        if not use_llm:
            print("  [INFO] USE_LLM set to false — using deterministic grounded manufacturing notes")
        else:
            print("  [WARN] OPENROUTER_API_KEY not set — using deterministic grounded manufacturing notes")
        return _fallback_notes(model_name, component_list, dims, colorway)

    from openai import OpenAI
    try:
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
        )
        start_total = perf_counter()

        print(f"  LLM ({model}): Generating complete manufacturing specification...")
        mfg_prompt = format_manufacturing_prompt(model_name, component_list, dims, colorway)
        t0 = perf_counter()
        full_text = _call(client, mfg_prompt, model=model, use_reasoning=use_reasoning)
        t1 = perf_counter()
        print(f"  [PERF] LLM call took {t1 - t0:.2f}s")

        # Parse sections
        bom_text, assembly_text, qa_text = parse_sections(full_text)

        total_time = perf_counter() - start_total
        print(f"  [PERF] Total LLM generation took {total_time:.2f}s")

        if not bom_text.strip() or not assembly_text.strip() or not qa_text.strip():
            raise ValueError("One or more LLM generated sections were empty or truncated.")

        return ManufacturingData(
            bom_text=bom_text,
            assembly_text=assembly_text,
            qa_text=qa_text,
            model_used=model,
            grounded=True,
        )
    except Exception as e:
        print(f"  [ERROR] run_chain failed with error: {e}. Falling back to deterministic notes.")
        return _fallback_notes(model_name, component_list, dims, colorway)
