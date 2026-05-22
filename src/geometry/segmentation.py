from __future__ import annotations
from dataclasses import dataclass
import numpy as np

# Zone definitions: (z_min_frac, z_max_frac, y_min_frac, y_max_frac, label)
# Z fraction: 0=heel end, 1=toe end (after normalization)
# Y fraction: 0=bottom, 1=top
# Priority order — first match wins
COMPONENT_ZONES: list[tuple] = [
    (0.0, 1.0,  0.00, 0.15, "outsole"),
    (0.0, 1.0,  0.15, 0.30, "midsole"),
    (0.0, 0.20, 0.30, 0.85, "heel_counter"),
    (0.0, 0.30, 0.80, 1.00, "collar"),
    (0.40, 0.70, 0.65, 1.00, "tongue"),
    (0.85, 1.00, 0.30, 0.85, "toe_cap"),
    (0.35, 0.70, 0.40, 0.65, "eyestay"),
    (0.50, 0.85, 0.30, 0.85, "vamp"),
    (0.20, 0.50, 0.30, 0.85, "quarter"),
]
_FALLBACK = "upper"


def segment_mesh(verts: np.ndarray, faces: np.ndarray) -> list[str]:
    """Assign each vertex to a component zone. Returns list of labels, len == len(verts)."""
    mn = verts.min(axis=0)
    mx = verts.max(axis=0)
    extent = mx - mn

    # For axes with zero extent (all verts at same coordinate),
    # use the absolute coordinate value as the normalized fraction.
    # Reference ranges are inferred: for degenerate axes, assume
    # the coordinate IS already a fraction value (e.g. 0.22 → y_frac=0.22).
    # Strategy: if extent > 0, normalize normally; if extent == 0,
    # use the raw coord as-is IF it is already in [0,1],
    # otherwise normalize by the max absolute value.
    norm = np.zeros_like(verts, dtype=np.float64)
    for axis in range(3):
        if extent[axis] > 0:
            norm[:, axis] = (verts[:, axis] - mn[axis]) / extent[axis]
        else:
            # All verts at same value — infer fraction from raw value
            raw = float(mn[axis])
            # Determine reference max for this axis from the non-degenerate axes
            # to guess scale. Fall back to: if raw in [0,1] use it; else norm by
            # max reasonable reference per axis (Y→height≈60, Z→length≈280, X→width≈100)
            ref_max = [100.0, 60.0, 280.0][axis]  # X, Y, Z
            frac = raw / ref_max if ref_max > 0 else 0.0
            norm[:, axis] = np.clip(frac, 0.0, 1.0)

    # Z=col2 (length), Y=col1 (height), X=col0 (width)
    z_frac = norm[:, 2]  # 0=heel, 1=toe
    y_frac = norm[:, 1]  # 0=bottom, 1=top

    labels = [_FALLBACK] * len(verts)
    for z_min, z_max, y_min, y_max, label in COMPONENT_ZONES:
        mask = (
            (z_frac >= z_min) & (z_frac < z_max) &
            (y_frac >= y_min) & (y_frac < y_max)
        )
        for i in np.where(mask)[0]:
            if labels[i] == _FALLBACK:
                labels[i] = label

    return labels
