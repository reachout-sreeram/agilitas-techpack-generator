from __future__ import annotations
import os
from dataclasses import dataclass

from src.llm.prompts import format_bom_prompt, format_assembly_prompt, format_qa_prompt


@dataclass
class ManufacturingData:
    bom_text: str
    assembly_text: str
    qa_text: str
    model_used: str
    grounded: bool


_PLACEHOLDER = "[API key required — set ANTHROPIC_API_KEY to generate specifications]"
_MODEL = "claude-sonnet-4-5"


def _display_dim(value) -> str:
    if value is None or value == 0:
        return "Not detected"
    return f"{value} mm"


def _fallback_notes(model_name: str, component_list: list[str], dims: dict, colorway: dict[str, dict]) -> ManufacturingData:
    components = sorted(component_list)
    bom_lines = [
        f"Deterministic manufacturing note set for {model_name}.",
        "",
        "Component and material basis:",
    ]
    for comp in components:
        color = colorway.get(comp, {})
        material = color.get("material") or "material to verify"
        pantone = color.get("pantone", {}).get("name") if isinstance(color.get("pantone"), dict) else color.get("pantone")
        hex_color = color.get("hex", "color not detected")
        bom_lines.append(f"- {comp.replace('_', ' ').title()}: {material}; color {hex_color}; Pantone/RAL approximation {pantone or 'not available'}.")

    assembly_lines = [
        "Construction notes:",
        "- Preserve outsole, midsole, upper, tongue, eyestay/overlay, heel counter, and collar as separately reviewed component zones when present.",
        "- Treat outsole/tread zones as rubber-family parts unless factory material sheet proves otherwise.",
        "- Treat midsole/foam zones as EVA/foam-family parts unless density and compound are specified separately.",
        "- Treat upper/vamp/quarter/tongue zones as textile or synthetic textile-family parts based on mesh/PBR clues.",
        "- Reinforcement zones such as eyestay, toe cap, overlay, and heel counter require manual confirmation of TPU, synthetic leather, or laminate construction.",
        "",
        "Measurement caveats:",
        f"- Full length: {_display_dim(dims.get('length_mm'))}",
        f"- Overall width: {_display_dim(dims.get('width_mm'))}",
        f"- Overall height: {_display_dim(dims.get('height_mm'))}",
        f"- Heel height: {_display_dim(dims.get('heel_height_mm'))}",
        f"- Sole thickness: {_display_dim(dims.get('sole_thickness_mm'))}",
        "- Values are mesh-derived and should be checked against last size, outsole mold, and physical sample before production release.",
        "",
        "Assumptions:",
        "- Source GLB exterior geometry is treated as the analyzed sample state.",
        "- Component names are deterministic zone labels, not supplier-confirmed pattern names.",
        "- PBR texture and material factors are used as visual clues only.",
    ]

    qa_lines = [
        "QA checklist:",
        "- Verify physical sample length, width, height, heel stack, and forefoot width against the measurement specification sheet.",
        "- Confirm material composition and supplier codes for each BOM component.",
        "- Confirm Pantone/RAL approximations with physical color chips under controlled lighting.",
        "- Inspect outsole alignment, bonding line continuity, toe spring/heel profile, and symmetry between medial/lateral sides.",
        "- Verify stitch, lace, eyelet, and reinforcement details manually where the mesh does not expose construction seams.",
        "",
        "Manual review required:",
        "- Collar opening, internal lining, stitch count, adhesive specification, compound hardness, density, and size grading.",
    ]

    return ManufacturingData(
        bom_text="\n".join(bom_lines),
        assembly_text="\n".join(assembly_lines),
        qa_text="\n".join(qa_lines),
        model_used="deterministic fallback",
        grounded=False,
    )


def _call(client, prompt: str) -> str:
    msg = client.messages.create(
        model=_MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def run_chain(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> ManufacturingData:
    api_key = os.environ.get("ANTHROPIC_API_KEY")

    if not api_key:
        print("  [WARN] ANTHROPIC_API_KEY not set — using deterministic grounded manufacturing notes")
        return _fallback_notes(model_name, component_list, dims, colorway)

    import anthropic
    client = anthropic.Anthropic(api_key=api_key)

    print("  LLM Step 1/3: Generating BOM...")
    bom_prompt = format_bom_prompt(model_name, component_list, dims, colorway)
    bom_text = _call(client, bom_prompt)

    print("  LLM Step 2/3: Generating assembly + stitch specs...")
    assembly_prompt = format_assembly_prompt(bom_text, dims)
    assembly_text = _call(client, assembly_prompt)

    print("  LLM Step 3/3: Generating QA criteria...")
    qa_prompt = format_qa_prompt(bom_text, assembly_text, dims)
    qa_text = _call(client, qa_prompt)

    return ManufacturingData(
        bom_text=bom_text,
        assembly_text=assembly_text,
        qa_text=qa_text,
        model_used=_MODEL,
        grounded=True,
    )
