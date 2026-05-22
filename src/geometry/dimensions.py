from __future__ import annotations
from dataclasses import dataclass
import numpy as np


@dataclass
class Dimensions:
    length_mm: float
    width_mm: float
    height_mm: float
    heel_height_mm: float
    forefoot_width_mm: float
    sole_thickness_mm: float
    collar_opening_mm: float
    vertex_count: int
    face_count: int


def compute_dimensions(verts: np.ndarray, faces: np.ndarray | None = None) -> Dimensions:
    mn, mx = verts.min(axis=0), verts.max(axis=0)
    length_mm = float(mx[2] - mn[2])   # Z
    width_mm  = float(mx[0] - mn[0])   # X
    height_mm = float(mx[1] - mn[1])   # Y

    z = verts[:, 2]
    y = verts[:, 1]
    x = verts[:, 0]

    # Heel height: rear 15% of length
    heel_mask = z < (mn[2] + length_mm * 0.15)
    heel_h = float(y[heel_mask].max() - y[heel_mask].min()) if heel_mask.any() else 0.0

    # Forefoot width: 55–85% from heel (toe side)
    ff_mask = (z > mn[2] + length_mm * 0.55) & (z < mn[2] + length_mm * 0.85)
    ff_w = float(x[ff_mask].max() - x[ff_mask].min()) if ff_mask.any() else width_mm * 0.80

    # Sole thickness: bottom 15% Y-extent
    sole_mask = y < (mn[1] + height_mm * 0.15)
    sole_t = float(y[sole_mask].max() - y[sole_mask].min()) if sole_mask.any() else 0.0

    # Collar opening: rear 20% Z, top 20% Y — X-range
    collar_mask = (z < mn[2] + length_mm * 0.20) & (y > mn[1] + height_mm * 0.80)
    collar_w = float(x[collar_mask].max() - x[collar_mask].min()) if collar_mask.any() else 0.0

    return Dimensions(
        length_mm=round(length_mm, 1),
        width_mm=round(width_mm, 1),
        height_mm=round(height_mm, 1),
        heel_height_mm=round(heel_h, 1),
        forefoot_width_mm=round(ff_w, 1),
        sole_thickness_mm=round(sole_t, 1),
        collar_opening_mm=round(collar_w, 1),
        vertex_count=len(verts),
        face_count=len(faces) if faces is not None else 0,
    )
