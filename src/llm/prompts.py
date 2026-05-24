from __future__ import annotations

GROUNDING_RULE = (
    "Use ONLY the values in the structured input below. "
    "Keep your reasoning and thinking process concise and brief. "
    "If a value (such as stitch type, thread, or adhesive) is not present in the input, write 'manual verification required' instead of inventing it. "
    "Never invent measurements, material names, thread sizes, or adhesives not present in the input."
)

BOM_PROMPT = """You are a footwear manufacturing specialist writing a Bill of Materials.

{grounding_rule}

EXTRACTED DATA:
Model: {model_name}
Components identified: {component_list}
Dimensions (mm): length={length_mm}, width={width_mm}, height={height_mm}, heel_height={heel_height_mm}, sole_thickness={sole_thickness_mm}
Component Color & Material specs (from UV sample & PBR analysis):
{colorway_table}
Inferred construction: low-top athletic trainer, cupsole/cement

Output a Bill of Materials table with exactly these columns:
| Component | Material Spec | Color (Pantone) | Color (HEX) | Qty | Unit |

Instructions:
1. For 'Material Spec', use the provided material family from the input (e.g., rubber, EVA foam, mesh textile, synthetic leather/suede, TPU reinforcement, lining textile, unknown).
2. For 'Color (Pantone)', use the provided Pantone match from the input. If it is approximate, write 'Nearest visual approximation' or note the accent color details.
3. Quantities must be scaled for ONE PAIR of shoes. For lateralized components (outsole, midsole, upper, vamp, quarter, tongue, eyestay, toe cap, heel counter, collar, lining, laces), output Qty 2 and Unit pcs.
4. If a component confidence is 'low', append ' (manual review required)' to the Component name.
5. End the output with exactly: TOTAL_COMPONENTS: <n>"""

ASSEMBLY_PROMPT = """You are a footwear manufacturing specialist writing assembly and stitching instructions.

{grounding_rule}

BOM (from previous step):
{bom_text}

DIMENSIONS (mm): length={length_mm}, width={width_mm}, height={height_mm}
Construction type: cupsole / cement lasted

Output two sections:

## Assembly Sequence
Number each step 1–10. Each step must name a specific component from the BOM.
Instructions:
- Lasting: Describe stretching the upper over the last and securing it to the insole board (lasting allowance). Do NOT write 'cement the upper to the last itself'.
- Bonding: For sole laying, specify standard physical pressure (e.g. 3.5 - 4.0 kgf/cm² for 10-12 seconds) and PU cement adhesive.
- Sewing: Specify lockstitch or double-needle sewing for attaching parts like eyestays, tongues, and overlays. Do NOT cement these parts as primary attachment.

## Stitching & SPI Specifications
A table with columns:
| Seam Location | Stitch Type | SPI | Thread Spec |
Include at least 5 seams. Reference actual components from BOM.
Important: If the stitch type, SPI, or thread spec is not explicitly in the BOM, write 'manual verification required' in that cell. Never hallucinate hand stitches (running stitch), apparel stitches (overlock, flatlock, chain stitch), or cotton threads. Footwear uppers use industrial lockstitching and polyester or nylon threads."""

QA_PROMPT = """You are a footwear QA engineer writing quality checkpoints.

{grounding_rule}

BOM:
{bom_text}

Assembly notes:
{assembly_text}

DIMENSIONS (mm): length={length_mm} ±2, width={width_mm} ±2, height={height_mm} ±3, heel_height={heel_height_mm} ±3

Output a QA Criteria table:
| # | Checkpoint | Specification | Tolerance | Pass/Fail Method |

Include exactly 10 rows. Every row must reference a specific dimension value, BOM component, color, or material family.
Instructions:
1. Do NOT write generic checkpoints like 'check quality' or 'ensure proper alignment'.
2. The Pass/Fail Method must be measurable and specify proper footwear inspection tools:
   - For dimensions: use digital calipers, depth gauges, or height gauges.
   - For colors: compare against certified Pantone reference under standard D65 lighting using a spectrophotometer (Delta E tolerance).
   - For sole bonding: specify mechanical peel testing (SATRA TM137) or visual/tactile edge deflection checks.
   - For foam/rubber hardness: use Asker C or Shore A durometer testing.
3. Every checkpoint must have a concrete, measurable pass/fail criterion."""


def format_bom_prompt(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> str:
    lines = []
    for comp, c in colorway.items():
        line = f"  - {comp}: color={c['hex']} → {c['pantone']['name']} (ΔE={c['pantone']['delta_e']:.1f}, {'approximate' if c['pantone'].get('approximate') else 'exact'}), material={c['material']}, finish={c['finish']}, confidence={c['confidence']}"
        if c.get("accent_hex") and c.get("accent_pantone"):
            ap_name = c['accent_pantone']['name'] if isinstance(c['accent_pantone'], dict) else c['accent_pantone']
            line += f", accent_color={c['accent_hex']} → {ap_name} (approx. {c['accent_pct']:.0f}% area)"
        lines.append(line)
    colorway_lines = "\n".join(lines)
    
    return BOM_PROMPT.format(
        grounding_rule=GROUNDING_RULE,
        model_name=model_name,
        component_list=", ".join(component_list),
        length_mm=dims["length_mm"],
        width_mm=dims["width_mm"],
        height_mm=dims["height_mm"],
        heel_height_mm=dims["heel_height_mm"],
        sole_thickness_mm=dims["sole_thickness_mm"],
        colorway_table=colorway_lines,
    )


def format_assembly_prompt(bom_text: str, dims: dict) -> str:
    return ASSEMBLY_PROMPT.format(
        grounding_rule=GROUNDING_RULE,
        bom_text=bom_text,
        length_mm=dims["length_mm"],
        width_mm=dims["width_mm"],
        height_mm=dims["height_mm"],
    )


def format_qa_prompt(bom_text: str, assembly_text: str, dims: dict) -> str:
    return QA_PROMPT.format(
        grounding_rule=GROUNDING_RULE,
        bom_text=bom_text,
        assembly_text=assembly_text,
        length_mm=dims["length_mm"],
        width_mm=dims["width_mm"],
        height_mm=dims["height_mm"],
        heel_height_mm=dims["heel_height_mm"],
    )


MANUFACTURING_PROMPT = """You are a footwear manufacturing specialist and QA engineer writing a complete footwear techpack manufacturing specification.

{grounding_rule}

EXTRACTED DATA:
Model: {model_name}
Components identified: {component_list}
Dimensions (mm): length={length_mm}, width={width_mm}, height={height_mm}, heel_height={heel_height_mm}, sole_thickness={sole_thickness_mm}
Component Color & Material specs (from PBR analysis):
{colorway_table}
Inferred construction: low-top athletic trainer, cupsole/cement

You must generate exactly three sections, each starting with the specified Markdown header:

## Material + Component Basis
Output a Bill of Materials table with exactly these columns:
| Component | Material Spec | Color (Pantone) | Color (HEX) | Qty | Unit |

Instructions for BOM:
1. For 'Material Spec', use the provided material family from the input (e.g., rubber, EVA foam, mesh textile, synthetic leather/suede, TPU reinforcement, lining textile, unknown).
2. For 'Color (Pantone)', use the provided Pantone match from the input. If it is approximate, write 'Nearest visual approximation' or note the accent color details.
3. Quantities must be scaled for ONE PAIR of shoes. For lateralized components (outsole, midsole, upper, vamp, quarter, tongue, eyestay, toe cap, heel counter, collar, lining, laces), output Qty 2 and Unit pcs.
4. If a component confidence is 'low', append ' (manual review required)' to the Component name.
5. End this section with exactly: TOTAL_COMPONENTS: <n>

## Construction Notes
Output two sub-sections:

### Assembly Sequence
Number each step 1–10. Each step must name a specific component from the BOM.
Instructions:
- Lasting: Describe stretching the upper over the last and securing it to the insole board (lasting allowance). Do NOT write 'cement the upper to the last itself'.
- Bonding: For sole laying, specify standard physical pressure (e.g. 3.5 - 4.0 kgf/cm² for 10-12 seconds) and PU cement adhesive.
- Sewing: Specify lockstitch or double-needle sewing for attaching parts like eyestays, tongues, and overlays. Do NOT cement these parts as primary attachment.

### Stitching & SPI Specifications
A table with columns:
| Seam Location | Stitch Type | SPI | Thread Spec |
Include at least 5 seams. Reference actual components from BOM.
Important: If the stitch type, SPI, or thread spec is not explicitly in the BOM, write 'manual verification required' in that cell. Never hallucinate hand stitches (running stitch), apparel stitches (overlock, flatlock, chain stitch), or cotton threads. Footwear uppers use industrial lockstitching and polyester or nylon threads.

## QA Checklist
Output a QA Criteria table:
| # | Checkpoint | Specification | Tolerance | Pass/Fail Method |

Include exactly 10 rows. Every row must reference a specific dimension value, BOM component, color, or material family.
Instructions:
1. Do NOT write generic checkpoints like 'check quality' or 'ensure proper alignment'.
2. The Pass/Fail Method must be measurable and specify proper footwear inspection tools:
   - For dimensions: use digital calipers, depth gauges, or height gauges.
   - For colors: compare against certified Pantone reference under standard D65 lighting using a spectrophotometer (Delta E tolerance).
   - For sole bonding: specify mechanical peel testing (SATRA TM137) or visual/tactile edge deflection checks.
   - For foam/rubber hardness: use durometer testing (Asker C or Shore A).
3. Every checkpoint must have a concrete, measurable pass/fail criterion.
"""

def format_manufacturing_prompt(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> str:
    lines = []
    for comp, c in colorway.items():
        line = f"  - {comp}: color={c['hex']} → {c['pantone']['name']} (ΔE={c['pantone']['delta_e']:.1f}, {'approximate' if c['pantone'].get('approximate') else 'exact'}), material={c['material']}, finish={c['finish']}, confidence={c['confidence']}"
        if c.get("accent_hex") and c.get("accent_pantone"):
            ap_name = c['accent_pantone']['name'] if isinstance(c['accent_pantone'], dict) else c['accent_pantone']
            line += f", accent_color={c['accent_hex']} → {ap_name} (approx. {c['accent_pct']:.0f}% area)"
        lines.append(line)
    colorway_lines = "\n".join(lines)

    return MANUFACTURING_PROMPT.format(
        grounding_rule=GROUNDING_RULE,
        model_name=model_name,
        component_list=", ".join(component_list),
        length_mm=dims["length_mm"],
        width_mm=dims["width_mm"],
        height_mm=dims["height_mm"],
        heel_height_mm=dims["heel_height_mm"],
        sole_thickness_mm=dims["sole_thickness_mm"],
        colorway_table=colorway_lines,
    )
