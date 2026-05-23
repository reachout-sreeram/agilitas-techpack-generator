# Footwear TechPack Generator V2

Generates shortlist-ready footwear TechPack PDFs from a `.glb` shoe model.

## Setup

```bash
conda create -n techpack python=3.11 -y
conda activate techpack
pip install -r requirements.txt
```

## Run

```bash
python -m src.pipeline \
  --glb path/to/shoe.glb \
  --output ./output \
  --renders-dir ./renders \
  --model-name "Shoe Name" \
  --reference-length-mm 280 \
  --seed 42
```

Set `ANTHROPIC_API_KEY` for optional LLM manufacturing specs. Without it, the generator produces deterministic grounded fallback notes from extracted components, materials, colors, and mesh measurements.

## Output

```
output/
├── 00_TECHPACK_COMPLETE.pdf   ← all sections merged
├── 01_cover.pdf
├── 02_sketches.pdf
├── 03_component_map.pdf
├── 04_technical_drawings.pdf
├── 05_materials_bom.pdf
├── 06_measurements.pdf
└── 07_manufacturing.pdf
```

**Expected runtime:** ~90–120 seconds on CPU (no GPU required).

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Required for Cap 5 LLM specs |

## Tests

```bash
python -m pytest tests/ -v
```

## Capabilities

- **Cap 1** Multi-view rendering with Playwright/model-viewer PBR screenshots
- **Cap 2** Mesh geometry analysis, standardized measurement callouts, confidence, methods, and sanity checks
- **Cap 3** Component map plus component-first BOM with material heuristics, colorway extraction, texture crops, and Pantone TCX approximation
- **Cap 4** 2D technical specification sheets using desaturated rendered views plus numbered dimension callouts
- **Cap 5** Manufacturing notes, QA checklist, assumptions, deterministic fallback, and optional grounded LLM generation

## Assumptions and Limitations

- Mesh dimensions are derived from loaded GLB vertices after scaling the longest axis to `--reference-length-mm`.
- The loader assumes a Y-up footwear orientation and infers length/width across horizontal axes. It does not perform CAD-grade last fitting.
- Measurements use robust mesh bounds and deterministic zone bands. Unreliable values are shown as `Not detected` rather than `0`.
- Heel height and sole thickness are proxy measurements unless the source mesh exposes clean outsole/midsole boundaries.
- Collar opening is reported only when exterior mesh geometry passes basic sanity checks.
- BOM material classifications are heuristic and component-name/zone/PBR based. Confirm supplier material codes, Pantone/RAL, texture, compound, hardness, density, and finish from physical swatches before production.
- The technical drawing sheet is a readable factory-style overlay on realistic renders, not true CAD lineart.
