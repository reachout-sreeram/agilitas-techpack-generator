from __future__ import annotations
from pathlib import Path
from typing import Optional

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from PIL import Image

# ── Camera views ──────────────────────────────────────────────────────────────
# (elevation_deg, azimuth_deg, title, filename_suffix)
VIEWS: list[tuple[float, float, str, str]] = [
    (20,  45,  "3/4 Front View",        "34_front"),
    (0,   90,  "Lateral (Outer) View",  "lateral"),
    (0,  270,  "Medial (Inner) View",   "medial"),
    (0,    0,  "Front View",            "front"),
    (0,  180,  "Rear View",             "rear"),
    (85,   0,  "Top View",              "top"),
    (-85,  0,  "Bottom / Outsole View", "bottom"),
]

# ── Lighting ──────────────────────────────────────────────────────────────────
# Three-point light setup in MODEL space (no view-space transformation needed
# because R.T @ R = I, so the rotation always cancels).
# Key light: front-above-right (+X, +Y, -Z in Y-up/Z-forward convention)
_KEY   = np.array([ 0.6,  0.8, -0.4], dtype=np.float32)
_FILL  = np.array([-0.5,  0.3,  0.5], dtype=np.float32)
_BACK  = np.array([ 0.0, -0.4,  0.6], dtype=np.float32)
for _l in (_KEY, _FILL, _BACK):
    _l /= (np.linalg.norm(_l) + 1e-9)

AMBIENT      = 0.40   # minimum brightness — prevents pure black faces
KEY_WEIGHT   = 0.40
FILL_WEIGHT  = 0.15
BACK_WEIGHT  = 0.05


def _rotation_matrix(elev_deg: float, azim_deg: float) -> np.ndarray:
    """Extrinsic rotation: first azimuth around Y, then elevation around X."""
    elev = np.radians(elev_deg)
    azim = np.radians(azim_deg)
    Ry = np.array([
        [ np.cos(azim), 0, np.sin(azim)],
        [0,             1, 0           ],
        [-np.sin(azim), 0, np.cos(azim)],
    ])
    Rx = np.array([
        [1, 0,            0           ],
        [0, np.cos(elev), -np.sin(elev)],
        [0, np.sin(elev),  np.cos(elev)],
    ])
    return Rx @ Ry


def _sample_face_colors(
    faces: np.ndarray,
    uvs: np.ndarray,
    diffuse: Image.Image,
) -> np.ndarray:
    """Sample diffuse texture at each face's UV centroid.  Returns (M,3) float [0,1]."""
    w, h   = diffuse.size
    arr    = np.array(diffuse).astype(np.float32) / 255.0   # (H, W, 3)
    uv0    = uvs[faces[:, 0]]
    uv1    = uvs[faces[:, 1]]
    uv2    = uvs[faces[:, 2]]
    uvc    = (uv0 + uv1 + uv2) / 3.0                        # centroid UV
    px     = np.clip((uvc[:, 0] * w).astype(int), 0, w - 1)
    py     = np.clip(((1.0 - uvc[:, 1]) * h).astype(int), 0, h - 1)  # flip V
    return arr[py, px]   # (M, 3)


def render_views(
    verts: np.ndarray,
    faces: np.ndarray,
    out_dir: Path,
    seed: int = 42,
    diffuse: Optional[Image.Image] = None,
    uvs: Optional[np.ndarray] = None,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    # Subsample faces for speed (max 40 k)
    rng = np.random.RandomState(seed)
    if len(faces) > 40_000:
        idx        = rng.choice(len(faces), 40_000, replace=False)
        faces_draw = faces[idx]
    else:
        faces_draw = faces.copy()

    # ── Base colours from texture or neutral gray ─────────────────────────────
    if diffuse is not None and uvs is not None and len(uvs) > 0:
        base_colors = _sample_face_colors(faces_draw, uvs, diffuse)   # (M,3)
    else:
        base_colors = np.full((len(faces_draw), 3), 0.72, dtype=np.float32)

    # ── Per-face normals in MODEL space ───────────────────────────────────────
    v0 = verts[faces_draw[:, 0]]
    v1 = verts[faces_draw[:, 1]]
    v2 = verts[faces_draw[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0).astype(np.float32)
    mag     = np.linalg.norm(normals, axis=1, keepdims=True)
    mag     = np.where(mag < 1e-9, 1.0, mag)
    normals /= mag

    centroids = (v0 + v1 + v2) / 3.0   # (M, 3)

    # ── Three-point shading (model space — rotation cancels) ──────────────────
    # Use abs() so inverted-winding meshes are still lit correctly.
    def _contrib(light_dir, weight):
        return weight * np.clip(np.abs(normals @ light_dir), 0, 1)

    shading = (
        AMBIENT
        + _contrib(_KEY,  KEY_WEIGHT)
        + _contrib(_FILL, FILL_WEIGHT)
        + _contrib(_BACK, BACK_WEIGHT)
    )   # range roughly [0.40 … 1.00]

    # ── Render each view ─────────────────────────────────────────────────────
    for elev, azim, title, suffix in VIEWS:
        R = _rotation_matrix(elev, azim)

        # Project to view space
        verts_v    = verts @ R.T           # (N, 3)
        centroids_v = centroids @ R.T      # (M, 3)

        # Back-to-front sort by view-space Z
        order = np.argsort(centroids_v[:, 2])

        face_colors = np.clip(base_colors * shading[:, None], 0, 1)

        tri_2d = np.stack([
            verts_v[faces_draw[:, 0], :2],
            verts_v[faces_draw[:, 1], :2],
            verts_v[faces_draw[:, 2], :2],
        ], axis=1)   # (M, 3, 2)

        fig, ax = plt.subplots(figsize=(8, 8), facecolor="white")
        col = PolyCollection(
            tri_2d[order],
            facecolors=face_colors[order],
            edgecolors="none",
            linewidths=0,
        )
        ax.add_collection(col)

        xy  = verts_v[:, :2]
        pad = 0.05 * (xy.max(axis=0) - xy.min(axis=0)).max()
        ax.set_xlim(xy[:, 0].min() - pad, xy[:, 0].max() + pad)
        ax.set_ylim(xy[:, 1].min() - pad, xy[:, 1].max() + pad)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(title, fontsize=11, pad=6, fontweight="bold", color="#1a1a2e")
        fig.patch.set_facecolor("white")
        plt.tight_layout(pad=0.5)

        out = out_dir / f"render_{suffix}.png"
        plt.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        paths.append(out)
        print(f"  Rendered: {out.name}")

    return paths
