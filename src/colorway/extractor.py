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


def _infer_material(roughness: float, has_normal_map: bool, metallic: float) -> str:
    if metallic > 0.5:
        return "metal hardware"
    for rule, label in _MATERIAL_RULES:
        if rule(roughness, has_normal_map):
            return label
    return "synthetic"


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

    if len(pixels) < 3:
        rgb = tuple(int(x) for x in pixels.mean(axis=0))
        hex_val = "#{:02X}{:02X}{:02X}".format(*rgb)
        return ZoneColor(hex=hex_val, rgb=rgb, pantone=nearest_pantone(rgb))

    k = min(3, len(pixels))
    km = KMeans(n_clusters=k, random_state=seed, n_init=5)
    km.fit(pixels)
    # Dominant = largest cluster
    counts = np.bincount(km.labels_)
    dominant_idx = counts.argmax()
    center = km.cluster_centers_[dominant_idx].astype(int)
    rgb = (int(center[0]), int(center[1]), int(center[2]))
    hex_val = "#{:02X}{:02X}{:02X}".format(*rgb)
    return ZoneColor(hex=hex_val, rgb=rgb, pantone=nearest_pantone(rgb))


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
        color.inferred_material = _infer_material(roughness, has_normal_map, metallic)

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
