#!/usr/bin/env python3
"""
TechPack V2 — CLI entry point.
Usage: python src/pipeline.py --glb path/to/shoe.glb [options]
"""
from __future__ import annotations
import argparse
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
load_dotenv("local.env")


from src.ingest.glb_loader import load_glb
from src.geometry.segmentation import segment_mesh
from src.geometry.dimensions import compute_dimensions
from src.rendering.playwright_renderer import render_views_playwright
from src.colorway.extractor import extract_colorway
from src.llm.chain import run_chain
from src.pdf.cover import CoverData, build_cover_pdf
from src.pdf.sketches import SketchesData, build_sketches_pdf
from src.pdf.component_map import ComponentMapData, build_component_map_pdf
from src.pdf.technical import TechnicalDrawingData, build_technical_pdf
from src.pdf.materials import MaterialsData, MaterialRow, build_materials_pdf
from src.pdf.measurements import MeasurementsData, build_measurements_pdf
from src.pdf.manufacturing import build_manufacturing_pdf
from src.pdf.merger import merge_pdfs


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate footwear TechPack PDFs from a .glb file")
    p.add_argument("--glb",               required=True,        help="Path to input .glb file")
    p.add_argument("--output",            default="./output",   help="Output directory for PDFs")
    p.add_argument("--renders-dir",       default="./renders",  help="Directory for intermediate render PNGs")
    p.add_argument("--model-name",        default="",           help="Shoe model name for PDF headers")
    p.add_argument("--reference-length-mm", type=float, default=280.0, help="Known shoe length in mm (default: 280 = US 9)")
    p.add_argument("--seed",              type=int,   default=42, help="Random seed for reproducibility")
    p.add_argument("--date",              default="",           help="Document date (default: today)")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    glb_path   = Path(args.glb)
    output_dir = Path(args.output)
    renders_dir = Path(args.renders_dir)
    run_date   = args.date or date.today().isoformat()
    model_name = args.model_name or glb_path.stem

    if not glb_path.exists():
        print(f"ERROR: GLB file not found: {glb_path}", file=sys.stderr)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)
    renders_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n=== TechPack V2 === {model_name} ===")
    print(f"Input : {glb_path}")
    print(f"Output: {output_dir}\n")

    # 1. Load GLB
    print("[1/7] Loading GLB...")
    mesh = load_glb(glb_path, reference_length_mm=args.reference_length_mm)
    print(f"  Vertices: {mesh.verts.shape[0]:,}  Faces: {mesh.faces.shape[0]:,}")
    print(f"  Textures: {list(mesh.textures.keys())}")

    # 2. Geometry analysis
    print("[2/7] Analysing geometry...")
    vertex_labels = segment_mesh(mesh.verts, mesh.faces)
    dims = compute_dimensions(mesh.verts, mesh.faces)
    print(f"  Length: {dims.length_mm}mm  Width: {dims.width_mm}mm  Height: {dims.height_mm}mm")
    unique_components = sorted(set(vertex_labels))
    print(f"  Components: {unique_components}")

    # 3. Multi-view renders (Cap 1)
    print("[3/7] Rendering views (Playwright PBR)...")
    render_paths = render_views_playwright(glb_path, renders_dir)

    side_render_path = next((p for p in render_paths if "lateral" in p.name), None)
    top_render_path = next((p for p in render_paths if "top" in p.name), None)
    bottom_render_path = next((p for p in render_paths if "bottom" in p.name), None)

    # 4. Colorway extraction (Cap 3)
    print("[4/7] Extracting colorway...")
    has_normal = "normal" in mesh.textures
    diffuse = mesh.textures.get("diffuse")
    colorway = None
    if diffuse:
        colorway = extract_colorway(
            mesh_verts=mesh.verts,
            mesh_uvs=mesh.uvs,
            vertex_labels=vertex_labels,
            diffuse=diffuse,
            roughness=mesh.roughness,
            metallic=mesh.metallic,
            has_normal_map=has_normal,
            out_dir=renders_dir / "swatches",
            seed=args.seed,
        )
        print(f"  Extracted {len(colorway.zones)} component colors")
    else:
        print("  [WARN] No diffuse texture found — colorway will be placeholder")

    # 5. LLM specs (Cap 5)
    print("[5/7] Generating manufacturing specifications...")
    colorway_dict = {}
    if colorway:
        for comp, zc in colorway.zones.items():
            colorway_dict[comp] = {
                "hex": zc.hex,
                "rgb": zc.rgb,
                "pantone": zc.pantone,
                "material": zc.inferred_material,
                "finish": zc.finish_hint,
                "texture": zc.texture_hint,
                "confidence": zc.confidence,
                "method": zc.detection_method,
                "accent_hex": zc.accent_hex,
                "accent_pantone": zc.accent_pantone,
                "accent_pct": zc.accent_pct,
            }

    dims_dict = {
        "length_mm": dims.length_mm,
        "width_mm": dims.width_mm,
        "height_mm": dims.height_mm,
        "heel_height_mm": dims.heel_height_mm,
        "sole_thickness_mm": dims.sole_thickness_mm,
        "forefoot_width_mm": dims.forefoot_width_mm,
        "collar_opening_mm": dims.collar_opening_mm,
        "heel_width_mm": dims.heel_width_mm,
    }
    mfg = run_chain(
        model_name=model_name,
        component_list=unique_components,
        dims=dims_dict,
        colorway=colorway_dict,
    )

    # 6. Build PDFs
    print("[6/7] Building TechPack PDFs...")

    mat_rows = []
    if colorway:
        for comp, zc in colorway.zones.items():
            pantone_display = zc.pantone["name"] + ("*" if zc.pantone.get("approximate") else "")
            mat_rows.append(MaterialRow(
                component=comp.replace("_", " ").title(),
                swatch_path=zc.swatch_path,
                composition=zc.inferred_material,
                pantone=pantone_display,
                hex_color=zc.hex,
                rgb=zc.rgb,
                source_clue=zc.source_clue,
                finish_hint=zc.finish_hint,
                texture_hint=zc.texture_hint,
                confidence=zc.confidence,
                detection_method=zc.detection_method,
                accent_hex=zc.accent_hex,
                accent_pantone=zc.accent_pantone["name"] if zc.accent_pantone else None,
                accent_pct=zc.accent_pct,
            ))

    # Cover
    cover_data = CoverData(
        model_name=model_name,
        date=run_date,
        source_file=glb_path.name,
        render_paths=render_paths,
        sections=[
            "Cover / Summary  ·  P.1",
            "Multi-view Render Sheet  ·  P.2–3",
            "Component Map + Material Basis  ·  P.4",
            "Measurement Callout Specification  ·  P.5",
            "BOM + Materials Sheet  ·  P.6",
            "Measurement Specification Sheet  ·  P.7",
            "Manufacturing Notes & QA  ·  P.8",
        ],
    )
    p_cover = build_cover_pdf(cover_data, output_dir / "01_cover.pdf")

    # Sketches
    sketches_data = SketchesData(
        model_name=model_name,
        date=run_date,
        side_render_path=side_render_path,
        top_render_path=top_render_path,
        render_paths=render_paths,
    )
    p_sketches = build_sketches_pdf(sketches_data, output_dir / "02_sketches.pdf")

    # Component map
    component_map_data = ComponentMapData(
        model_name=model_name,
        date=run_date,
        rows=mat_rows,
        side_render_path=side_render_path,
        top_render_path=top_render_path,
    )
    p_component_map = build_component_map_pdf(component_map_data, output_dir / "03_component_map.pdf")

    # Technical drawing + dimension overlays
    tech_data = TechnicalDrawingData(
        model_name=model_name,
        date=run_date,
        dims=dims,
        side_render_path=side_render_path,
        top_render_path=top_render_path,
        bottom_render_path=bottom_render_path,
    )
    p_technical = build_technical_pdf(tech_data, output_dir / "04_technical_drawings.pdf")

    # Materials
    mat_data = MaterialsData(model_name=model_name, date=run_date, rows=mat_rows)
    p_materials = build_materials_pdf(mat_data, output_dir / "05_materials_bom.pdf")

    # Measurements
    meas_data = MeasurementsData(
        model_name=model_name,
        date=run_date,
        dims=dims,
        side_render_path=side_render_path,
        top_render_path=top_render_path,
    )
    p_measurements = build_measurements_pdf(meas_data, output_dir / "06_measurements.pdf")

    # Manufacturing specs
    p_mfg = build_manufacturing_pdf(mfg, model_name, run_date, output_dir / "07_manufacturing.pdf")

    # Merge
    complete = merge_pdfs(
        [p_cover, p_sketches, p_component_map, p_technical, p_materials, p_measurements, p_mfg],
        output_dir / "00_TECHPACK_COMPLETE.pdf",
    )

    print(f"\n✓ Done. TechPack written to: {output_dir.resolve()}")
    print(f"  Complete document: {complete}")


if __name__ == "__main__":
    main()
