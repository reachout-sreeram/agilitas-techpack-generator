# Footwear TechPack Generator V2

Generates factory-ready TechPack PDFs from a `.glb` shoe model.

## Setup

```bash
conda create -n techpack python=3.11 -y
conda activate techpack
pip install -r requirements.txt
```

## Run

```bash
python src/pipeline.py \
  --glb path/to/shoe.glb \
  --output ./output \
  --model-name "Shoe Name" \
  --reference-length-mm 280 \
  --seed 42
```

Set `ANTHROPIC_API_KEY` for LLM manufacturing specs (Cap 5). Without it, specs show a placeholder.

## Output

```
output/
├── 00_TECHPACK_COMPLETE.pdf   ← all sections merged
├── 01_cover.pdf
├── 02_sketches.pdf
├── 03_materials_bom.pdf
├── 04_measurements.pdf
└── 05_manufacturing.pdf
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

- **Cap 1** Multi-view rendering (Painter's algorithm, Lambert shading)
- **Cap 2** Geometry segmentation + dimensions
- **Cap 3** Per-zone colorway + Pantone TCX matching
- **Cap 4** 2D lineart technical drawings
- **Cap 5** LLM manufacturing specs (3-step grounded chain)
