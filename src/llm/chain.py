from __future__ import annotations
import os
from dataclasses import dataclass
from time import perf_counter

from src.llm.prompts import format_bom_prompt, format_assembly_prompt, format_qa_prompt


@dataclass
class ManufacturingData:
    bom_text: str
    assembly_text: str
    qa_text: str
    model_used: str
    grounded: bool


_PLACEHOLDER = "[API key required — set groq_api_key to generate specifications]"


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


def _call(client, prompt: str) -> str:
    response = client.chat.completions.create(
        model="deepseek/deepseek-v4-flash",
        messages=[{"role": "user", "content": prompt}],
        extra_body={"reasoning": {"enabled": True}},
        max_tokens=4096,
    )
    raw_content = response.choices[0].message.content or ""
    return _clean_thinking(raw_content)


def run_chain(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> ManufacturingData:
    use_llm = os.environ.get("USE_LLM", "true").lower() in ("true", "1", "yes")
    api_key = os.environ.get("OPENROUTER_API_KEY")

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

        print("  LLM Step 1/3: Generating BOM...")
        bom_prompt = format_bom_prompt(model_name, component_list, dims, colorway)
        t0 = perf_counter()
        bom_text = _call(client, bom_prompt)
        t1 = perf_counter()
        print(f"  [PERF] Step 1 BOM took {t1 - t0:.2f}s")

        print("  LLM Step 2/3: Generating assembly + stitch specs...")
        assembly_prompt = format_assembly_prompt(bom_text, dims)
        t0 = perf_counter()
        assembly_text = _call(client, assembly_prompt)
        t1 = perf_counter()
        print(f"  [PERF] Step 2 Assembly took {t1 - t0:.2f}s")

        print("  LLM Step 3/3: Generating QA criteria...")
        qa_prompt = format_qa_prompt(bom_text, assembly_text, dims)
        t0 = perf_counter()
        qa_text = _call(client, qa_prompt)
        t1 = perf_counter()
        print(f"  [PERF] Step 3 QA took {t1 - t0:.2f}s")

        total_time = perf_counter() - start_total
        print(f"  [PERF] Total LLM generation took {total_time:.2f}s")

        if not bom_text.strip() or not assembly_text.strip() or not qa_text.strip():
            raise ValueError("One or more LLM generated sections were empty or truncated.")

        return ManufacturingData(
            bom_text=bom_text,
            assembly_text=assembly_text,
            qa_text=qa_text,
            model_used="deepseek/deepseek-v4-flash",
            grounded=True,
        )
    except Exception as e:
        print(f"  [ERROR] run_chain failed with error: {e}. Falling back to deterministic notes.")
        return _fallback_notes(model_name, component_list, dims, colorway)
