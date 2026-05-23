from __future__ import annotations
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from PIL import Image
from scipy.ndimage import binary_dilation, binary_erosion, gaussian_filter

from src.rendering.painter import _rotation_matrix, _sample_face_colors

# ── Views produced for lineart ────────────────────────────────────────────────
LINEART_VIEWS: list[tuple[float, float, str, str]] = [
    (0,   90,  "Lateral View", "lateral"),
    (0,  270,  "Medial View",  "medial"),
    (85,   0,  "Top View",     "top"),
    (0,    0,  "Front View",   "front"),
    (0,  180,  "Rear View",    "rear"),
]

OUTLINE_COLOR  = np.array([26,  26,  46],  dtype=np.uint8)   # #1a1a2e (navy)
OUTLINE_PX     = 4    # dilation radius for the outer stroke
FILL_LIGHTEN   = 0.30 # how much to lighten texture colors toward white (0=unchanged, 1=white)


@dataclass
class LineartResult:
    paths: dict[str, Path]        # suffix → path
    view_bounds: dict[str, tuple] # suffix → (xmin, xmax, ymin, ymax)


def _lighten(colors: np.ndarray, amount: float) -> np.ndarray:
    """Linearly interpolate each RGB color toward white by `amount`."""
    return colors + (1.0 - colors) * amount


def _render_flat_silhouette(
    verts: np.ndarray,
    faces: np.ndarray,
    R: np.ndarray,
    face_colors: np.ndarray,
    dpi: int = 180,
    figsize: tuple = (10, 8),
) -> tuple[np.ndarray, float, float, float, float]:
    """
    Render the shoe as a flat filled polygon collection from the given camera.
    Returns (image_array H×W×3 uint8, xmin, xmax, ymin, ymax).
    """
    verts_v = verts @ R.T   # (N, 3) view space
    centroids = (
        verts_v[faces[:, 0]]
        + verts_v[faces[:, 1]]
        + verts_v[faces[:, 2]]
    ) / 3.0
    order = np.argsort(centroids[:, 2])   # back-to-front

    tri_2d = np.stack([
        verts_v[faces[:, 0], :2],
        verts_v[faces[:, 1], :2],
        verts_v[faces[:, 2], :2],
    ], axis=1)   # (M, 3, 2)

    xy  = verts_v[:, :2]
    pad = 0.07 * (xy.max(axis=0) - xy.min(axis=0)).max()
    xmin, xmax = float(xy[:, 0].min()) - pad, float(xy[:, 0].max()) + pad
    ymin, ymax = float(xy[:, 1].min()) - pad, float(xy[:, 1].max()) + pad

    fig, ax = plt.subplots(figsize=figsize, facecolor="white")
    col = PolyCollection(
        tri_2d[order],
        facecolors=face_colors[order],
        edgecolors="none",
        linewidths=0,
    )
    ax.add_collection(col)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor("white")
    plt.tight_layout(pad=0)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    arr = np.array(Image.open(buf).convert("RGB"))
    return arr, xmin, xmax, ymin, ymax


def _add_clean_outline(img_arr: np.ndarray, outline_px: int) -> np.ndarray:
    """
    Given a rendered image (white background), extract the shoe silhouette mask,
    dilate it, XOR to get a border ring, and paint it with OUTLINE_COLOR.
    Returns a new uint8 RGB array.
    """
    result = img_arr.copy()

    # Shoe mask = any pixel that is not near-white
    mask = (
        (img_arr[:, :, 0] < 245)
        | (img_arr[:, :, 1] < 245)
        | (img_arr[:, :, 2] < 245)
    )
    if mask.sum() == 0:
        return result

    # Smooth mask to remove stray anti-aliasing pixels
    mask = binary_dilation(mask, iterations=1)

    # Outer border = dilated − original
    dilated  = binary_dilation(mask, iterations=outline_px)
    border   = dilated & ~mask

    # Paint border
    result[border] = OUTLINE_COLOR
    return result


def render_lineart(
    verts: np.ndarray,
    faces: np.ndarray,
    out_dir: Path,
    diffuse: Optional[Image.Image] = None,
    uvs: Optional[np.ndarray] = None,
) -> LineartResult:
    """
    Produce flat-colored technical illustration images:
      - Shoe interior filled with (lightened) texture color
      - Clean, constant-width navy outline around the silhouette
      - White background
    No interior mesh edges are drawn — only the outer silhouette.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    view_bounds: dict[str, tuple] = {}

    # ── Pre-compute base face colors ─────────────────────────────────────────
    if diffuse is not None and uvs is not None and len(uvs) > 0:
        raw_colors = _sample_face_colors(faces, uvs, diffuse)   # (M, 3) float32 0-1
    else:
        raw_colors = np.full((len(faces), 3), 0.82, dtype=np.float32)

    # Lighten toward white for the illustration look
    fill_colors = np.clip(_lighten(raw_colors, FILL_LIGHTEN), 0, 1)

    # ── Per-view render ───────────────────────────────────────────────────────
    for elev, azim, title, suffix in LINEART_VIEWS:
        R = _rotation_matrix(elev, azim)

        # 1. Render flat filled silhouette
        img_arr, xmin, xmax, ymin, ymax = _render_flat_silhouette(
            verts, faces, R, fill_colors, dpi=180, figsize=(10, 8)
        )

        # 2. Add clean outline
        img_arr = _add_clean_outline(img_arr, OUTLINE_PX)

        # 3. Save
        out = out_dir / f"lineart_{suffix}.png"
        Image.fromarray(img_arr).save(out)
        paths[suffix] = out
        view_bounds[suffix] = (xmin, xmax, ymin, ymax)
        print(f"  Lineart: {out.name}")

    return LineartResult(paths=paths, view_bounds=view_bounds)
