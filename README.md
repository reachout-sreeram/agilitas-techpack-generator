# Footwear TechPack Generator V2

## Setup

```bash
uv sync
uv run playwright install chromium
```

## Run

```bash
uv run python -m src.pipeline \
  --glb path/to/shoe.glb \
  --output ./output \
  --renders-dir ./renders \
  --model-name "Shoe Name" \
  --date 2026-05-24
```

Set `OPENROUTER_API_KEY` for optional LLM manufacturing specs through OpenRouter. Without it, or when `USE_LLM=false`, the generator produces deterministic grounded fallback notes from extracted components, materials, colors, and mesh measurements.

## Output

Sample inputs and generated TechPack outputs are included in this repo:

- [Input GLB files](input_data/)
- [Provided sample input GLB](input_data/shoe.glb)
- [Nike research/evaluation input GLB](input_data/nike.glb)
- [All generated TechPack outputs](techpack_outputs/)
- [Provided New Balance sample output folder](techpack_outputs/given_sample%28new%20balance%29/)
- [Nike research/evaluation output folder](techpack_outputs/nike/)

### New Balance Sample Preview

[![New Balance TechPack PDF preview](techpack_outputs/given_sample%28new%20balance%29/preview.png)](techpack_outputs/given_sample%28new%20balance%29/00_TECHPACK_COMPLETE.pdf)

[Open the complete New Balance TechPack PDF](techpack_outputs/given_sample%28new%20balance%29/00_TECHPACK_COMPLETE.pdf)

The New Balance sample is the provided reference/sample output. The Nike output is an additional research/evaluation run used to check how well the generator performs on another shoe model.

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
| `USE_LLM` | `true` | Set to `false` to skip LLM generation and use deterministic grounded manufacturing notes |
| `OPENROUTER_API_KEY` | none | Required for optional OpenRouter-backed Cap 5 LLM specs |
| `OPENROUTER_MODEL` | `deepseek/deepseek-v4-flash` | OpenRouter model ID used for manufacturing specs |
| `OPENROUTER_REASONING` | `false` | Set to `true` to request reasoning support from compatible OpenRouter models |

Environment variables are loaded from `local.env` when present. A sample deployment env file is available at [deploy.env](deploy.env).

## Tests

```bash
uv run pytest tests/ -v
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
