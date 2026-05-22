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
        print("  [WARN] ANTHROPIC_API_KEY not set — manufacturing specs will be placeholder")
        return ManufacturingData(
            bom_text=_PLACEHOLDER,
            assembly_text=_PLACEHOLDER,
            qa_text=_PLACEHOLDER,
            model_used="none",
            grounded=False,
        )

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
