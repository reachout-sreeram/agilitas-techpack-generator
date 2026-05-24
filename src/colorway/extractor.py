from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.cluster import KMeans

from src.colorway.pantone import nearest_pantone, PantoneMatch


@dataclass
class ZoneColor:
    hex: str
    rgb: tuple[int, int, int]
    pantone: PantoneMatch
    swatch_path: Path | None = None
    inferred_material: str = "unknown"
    finish_hint: str = "matte"
    texture_hint: str = "not detected"
    metallic_hint: str = "non-metallic"
    confidence: str = "low"
    detection_method: str = "texture UV sample"
    source_clue: str = ""
    accent_hex: str | None = None
    accent_pantone: PantoneMatch | None = None
    accent_pct: float | None = None

    def __getitem__(self, key: str):
        return getattr(self, key)


@dataclass
class ColorwayResult:
    zones: dict[str, ZoneColor]  # component_label → ZoneColor


_FALLBACK_GRAY = ZoneColor(
    hex="#808080",
    rgb=(128, 128, 128),
    pantone={"name": "Unknown", "hex": "#808080", "delta_e": 99.0, "approximate": True},
    inferred_material="unknown",
)

_MATERIAL_RULES = [
    (lambda r, has_normal: r < 0.3 and not has_normal, "synthetic leather"),
    (lambda r, has_normal: 0.3 <= r < 0.6 and has_normal, "leather / suede"),
    (lambda r, has_normal: r >= 0.7, "polyester mesh / rubber"),
]


def _finish_hint(roughness: float, metallic: float) -> str:
    if metallic > 0.5:
        return "metallic sheen"
    if roughness < 0.28:
        return "smooth / glossy"
    if roughness > 0.68:
        return "matte / textured"
    return "satin / semi-matte"


def _component_material(label: str, roughness: float, has_normal_map: bool, metallic: float) -> tuple[str, str]:
    clue = label.lower().replace(" ", "_")
    if metallic > 0.5:
        return "metal hardware", "high"
    if any(token in clue for token in ("outsole", "tread", "rubber")):
        return "rubber", "high"
    if any(token in clue for token in ("midsole", "foam", "eva")):
        return "EVA foam", "high"
    if any(token in clue for token in ("collar", "lining")):
        return "lining textile", "medium"
    if any(token in clue for token in ("lace", "shoelace")):
        return "lace textile", "medium"
    if any(token in clue for token in ("tongue", "vamp", "quarter", "mesh", "upper")):
        material = "mesh textile" if has_normal_map or roughness >= 0.55 else "synthetic leather/suede"
        return material, "medium"
    if any(token in clue for token in ("eyestay", "overlay", "counter", "toe_cap", "toe", "heel_counter")):
        material = "TPU reinforcement" if roughness < 0.5 else "synthetic leather/suede"
        return material, "medium"
    return "unknown", "low"


def _infer_material(roughness: float, has_normal_map: bool, metallic: float) -> str:
    if metallic > 0.5:
        return "metal hardware"
    if has_normal_map:
        return "mesh textile"
    if roughness < 0.38:
        return "TPU reinforcement"
    if roughness > 0.75:
        return "mesh textile"
    return "synthetic leather/suede"


def extract_zone_color(
    diffuse: Image.Image,
    uvs: np.ndarray,
    seed: int = 42,
) -> ZoneColor:
    if len(uvs) == 0:
        return _FALLBACK_GRAY

    w, h = diffuse.size
    arr = np.array(diffuse)

    # Sample pixels at UV coordinates
    px = np.clip((uvs[:, 0] * w).astype(int), 0, w - 1)
    py = np.clip(((1 - uvs[:, 1]) * h).astype(int), 0, h - 1)  # flip Y
    pixels = arr[py, px].astype(float)
    if pixels.shape[-1] == 4:
        pixels = pixels[:, :3]

    if len(pixels) < 3:
        rgb = tuple(int(x) for x in pixels.mean(axis=0))
        hex_val = "#{:02X}{:02X}{:02X}".format(*rgb)
        return ZoneColor(hex=hex_val, rgb=rgb, pantone=nearest_pantone(rgb))

    # Shadow filtering: filter out pixels with brightness < 55
    brightness = 0.299 * pixels[:, 0] + 0.587 * pixels[:, 1] + 0.114 * pixels[:, 2]
    shadow_mask = brightness < 55.0
    
    # Keep shadow pixels only if they make up > 90% of the component area
    if shadow_mask.sum() > len(pixels) * 0.90:
        filtered_pixels = pixels
    else:
        filtered_pixels = pixels[~shadow_mask]

    if len(filtered_pixels) < 3:
        rgb = tuple(int(x) for x in pixels.mean(axis=0))
        hex_val = "#{:02X}{:02X}{:02X}".format(*rgb)
        return ZoneColor(hex=hex_val, rgb=rgb, pantone=nearest_pantone(rgb))

    k = min(3, len(filtered_pixels))
    km = KMeans(n_clusters=k, random_state=seed, n_init=5)
    km.fit(filtered_pixels)
    counts = np.bincount(km.labels_)
    
    # Sort clusters by size
    sorted_indices = np.argsort(-counts)
    dom_idx = sorted_indices[0]
    dom_center = km.cluster_centers_[dom_idx].astype(int)
    dom_rgb = (int(dom_center[0]), int(dom_center[1]), int(dom_center[2]))
    dom_hex = "#{:02X}{:02X}{:02X}".format(*dom_rgb)
    dom_pantone = nearest_pantone(dom_rgb)
    
    # Create the ZoneColor with dominant color
    zc = ZoneColor(hex=dom_hex, rgb=dom_rgb, pantone=dom_pantone)
    
    # Check for a distinct secondary accent color
    from src.colorway.pantone import _delta_e_cie2000, _rgb_to_lab
    dom_lab = _rgb_to_lab(*dom_rgb)
    for idx in sorted_indices[1:]:
        pct = counts[idx] / len(filtered_pixels) * 100
        if pct >= 8.0:
            center = km.cluster_centers_[idx].astype(int)
            rgb = (int(center[0]), int(center[1]), int(center[2]))
            lab = _rgb_to_lab(*rgb)
            de = _delta_e_cie2000(dom_lab, lab)
            if de > 12.0:
                zc.accent_hex = "#{:02X}{:02X}{:02X}".format(*rgb)
                zc.accent_pantone = nearest_pantone(rgb)
                zc.accent_pct = float(pct)
                break # Only extract the strongest accent
                
    return zc


def extract_colorway(
    mesh_verts: np.ndarray,
    mesh_uvs: np.ndarray,
    vertex_labels: list[str],
    diffuse: Image.Image,
    roughness: float,
    metallic: float,
    has_normal_map: bool,
    out_dir: Path,
    seed: int = 42,
) -> ColorwayResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    zones: dict[str, ZoneColor] = {}
    unique_labels = sorted(set(vertex_labels))

    for label in unique_labels:
        mask = np.array([l == label for l in vertex_labels])
        zone_uvs = mesh_uvs[mask]
        color = extract_zone_color(diffuse, zone_uvs, seed=seed)
        material, confidence = _component_material(label, roughness, has_normal_map, metallic)
        if confidence == "low":
            material = _infer_material(roughness, has_normal_map, metallic)
        color.inferred_material = material
        color.finish_hint = _finish_hint(roughness, metallic)
        color.texture_hint = "normal map present" if has_normal_map else "flat texture / no normal map"
        color.metallic_hint = "metallic" if metallic > 0.5 else "non-metallic"
        color.confidence = confidence
        color.detection_method = "component zone + UV dominant color + PBR factors"
        color.source_clue = label

        # Save swatch crop (32×32 from UV centroid)
        if len(zone_uvs) > 0:
            cx = int(zone_uvs[:, 0].mean() * diffuse.width)
            cy = int((1 - zone_uvs[:, 1].mean()) * diffuse.height)
            half = 64
            box = (
                max(0, cx - half), max(0, cy - half),
                min(diffuse.width, cx + half), min(diffuse.height, cy + half),
            )
            crop = diffuse.crop(box).resize((64, 64))
            swatch_path = out_dir / f"swatch_{label}.png"
            crop.save(swatch_path)
            color.swatch_path = swatch_path

        zones[label] = color

    return ColorwayResult(zones=zones)
