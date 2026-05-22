from __future__ import annotations

GROUNDING_RULE = (
    "Use ONLY the values in the structured input below. "
    "If a value is not present in the input, write [INFERRED] and briefly state your reasoning. "
    "Never invent measurements or material names not present in the input."
)

BOM_PROMPT = """You are a footwear manufacturing specialist writing a Bill of Materials.

{grounding_rule}

EXTRACTED DATA:
Model: {model_name}
Components identified: {component_list}
Dimensions (mm): length={length_mm}, width={width_mm}, height={height_mm}, heel_height={heel_height_mm}, sole_thickness={sole_thickness_mm}
Colorway per component (HEX → nearest Pantone):
{colorway_table}
Inferred construction: low-top athletic trainer, cupsole/cement

Output a Bill of Materials table with exactly these columns:
| Component | Material Spec | Color (Pantone) | Color (HEX) | Qty | Unit |

Include every component in the list above. Be concise and factory-appropriate.
End with: TOTAL_COMPONENTS: <n>"""

ASSEMBLY_PROMPT = """You are a footwear manufacturing specialist writing assembly and stitching instructions.

{grounding_rule}

BOM (from previous step):
{bom_text}

DIMENSIONS (mm): length={length_mm}, width={width_mm}, height={height_mm}
Construction type: cupsole / cement lasted

Output two sections:

## Assembly Sequence
Number each step 1–10. Each step must name a specific component from the BOM.

## Stitching & SPI Specifications
A table with columns:
| Seam Location | Stitch Type | SPI | Thread Spec |
Include at least 5 seams. SPI = stitches per inch. Reference actual components from BOM."""

QA_PROMPT = """You are a footwear QA engineer writing quality checkpoints.

{grounding_rule}

BOM:
{bom_text}

Assembly notes:
{assembly_text}

DIMENSIONS (mm): length={length_mm} ±2, width={width_mm} ±2, height={height_mm} ±3, heel_height={heel_height_mm} ±3

Output a QA Criteria table:
| # | Checkpoint | Specification | Tolerance | Pass/Fail Method |

Include exactly 10 rows. Every row must reference a specific dimension value or BOM component above.
Never write generic checkpoints like "check quality" — each must be measurable."""


def format_bom_prompt(
    model_name: str,
    component_list: list[str],
    dims: dict,
    colorway: dict[str, dict],
) -> str:
    colorway_lines = "\n".join(
        f"  {comp}: {c['hex']} → {c['pantone']['name']} (ΔE={c['pantone']['delta_e']:.1f})"
        for comp, c in colorway.items()
    )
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
