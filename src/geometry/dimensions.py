from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np


@dataclass
class MeasurementSpec:
    name: str
    value_mm: float | None
    tolerance_mm: float
    method: str
    confidence: str
    notes: str = ""

    @property
    def display_value(self) -> str:
        if self.value_mm is None or self.value_mm <= 0:
            return "Not detected"
        return f"{self.value_mm:.0f}"


@dataclass
class Dimensions:
    length_mm: float
    width_mm: float
    height_mm: float
    heel_height_mm: float
    forefoot_width_mm: float
    sole_thickness_mm: float
    collar_opening_mm: float | None
    heel_width_mm: float | None
    vertex_count: int
    face_count: int
    axis_map: dict[str, int] = field(default_factory=dict)
    measurements: list[MeasurementSpec] = field(default_factory=list)


def _robust_bounds(values: np.ndarray, low: float = 0.5, high: float = 99.5) -> tuple[float, float]:
    lo, hi = np.percentile(values, [low, high])
    return float(lo), float(hi)


def _range(values: np.ndarray) -> float | None:
    if values.size < 3:
        return None
    return float(values.max() - values.min())


def _fmt(value: float | None) -> float:
    return round(float(value), 1) if value is not None and value > 0 else 0.0


def _sanity(value: float | None, minimum: float, maximum: float) -> bool:
    return value is not None and minimum <= value <= maximum


def compute_dimensions(verts: np.ndarray, faces: np.ndarray | None = None) -> Dimensions:
    if len(verts) == 0:
        raise ValueError("Cannot compute dimensions for empty vertex array")

    # Use the existing Y-up convention, but infer the long and wide horizontal
    # axes so exported X/Z orientation differences do not silently corrupt specs.
    robust = np.array([_robust_bounds(verts[:, i]) for i in range(3)])
    extents = robust[:, 1] - robust[:, 0]
    height_axis = 1
    horizontal_axes = [0, 2]
    length_axis = max(horizontal_axes, key=lambda axis: extents[axis])
    width_axis = min(horizontal_axes, key=lambda axis: extents[axis])

    x = verts[:, width_axis]
    y = verts[:, height_axis]
    z = verts[:, length_axis]

    mn_x, mx_x = _robust_bounds(x)
    mn_y, mx_y = _robust_bounds(y)
    mn_z, mx_z = _robust_bounds(z)

    length_mm = float(mx_z - mn_z)
    width_mm = float(mx_x - mn_x)
    height_mm = float(mx_y - mn_y)

    z_frac = (z - mn_z) / max(length_mm, 1e-6)
    y_frac = (y - mn_y) / max(height_mm, 1e-6)

    # Heel height: rear geometry envelope. This is useful for callouts but is
    # labeled as an inferred rear stack/profile unless component data improves it.
    heel_mask = (z_frac >= 0.00) & (z_frac <= 0.18)
    heel_h = _range(y[heel_mask])
    if not _sanity(heel_h, 8.0, max(90.0, height_mm * 0.95)):
        heel_h = None

    # Forefoot and heel widths from length bands, not rendered pixels.
    ff_mask = (z_frac >= 0.55) & (z_frac <= 0.85)
    ff_w = _range(x[ff_mask])
    if ff_w is not None:
        ff_w = min(ff_w, width_mm)
    if not _sanity(ff_w, width_mm * 0.35, width_mm * 1.05):
        ff_w = None

    heel_w_mask = (z_frac >= 0.05) & (z_frac <= 0.30)
    heel_w = _range(x[heel_w_mask])
    if heel_w is not None:
        heel_w = min(heel_w, width_mm)
    if not _sanity(heel_w, width_mm * 0.25, width_mm * 1.05):
        heel_w = None

    # Sole thickness proxy: vertical extent of the lower geometry band.
    sole_mask = y_frac <= 0.16
    sole_t = _range(y[sole_mask])
    if not _sanity(sole_t, 4.0, min(45.0, height_mm * 0.45)):
        sole_t = None

    # Collar opening is especially fragile from raw vertices. Only report it if
    # enough top/rear points form a plausible opening width.
    collar_mask = (z_frac <= 0.28) & (y_frac >= 0.72)
    collar_w = _range(x[collar_mask])
    collar_count = int(collar_mask.sum())
    if collar_count < max(20, len(verts) * 0.002) or not _sanity(collar_w, width_mm * 0.20, width_mm * 0.85):
        collar_w = None

    def spec(name: str, value: float | None, tol: float, method: str, confidence: str, notes: str = "") -> MeasurementSpec:
        return MeasurementSpec(
            name=name,
            value_mm=round(value, 1) if value is not None and value > 0 else None,
            tolerance_mm=tol,
            method=method,
            confidence=confidence,
            notes=notes,
        )

    measurements = [
        spec("Full length", length_mm, 2.0, f"Robust mesh bounding range on axis {length_axis}", "high"),
        spec("Overall width", width_mm, 2.0, f"Robust mesh bounding range on axis {width_axis}", "high"),
        spec("Overall height", height_mm, 3.0, "Robust mesh bounding range on Y axis", "high"),
        spec("Forefoot width", ff_w, 2.0, "Mesh X-range in 55-85% length band", "medium" if ff_w else "low"),
        spec("Heel width", heel_w, 2.0, "Mesh X-range in 5-30% length band", "medium" if heel_w else "low"),
        spec(
            "Heel height",
            heel_h,
            3.0,
            "Rear 0-18% length vertical envelope",
            "medium" if heel_h else "low",
            "Includes rear upper profile when outsole/midsole boundary is not separable." if heel_h else "Rear band failed sanity checks.",
        ),
        spec(
            "Sole thickness",
            sole_t,
            2.0,
            "Lower 16% mesh vertical band",
            "medium" if sole_t else "low",
            "Proxy measurement; verify from section cut or physical sample." if sole_t else "Lower sole band not reliably separable.",
        ),
        spec(
            "Collar opening",
            collar_w,
            2.0,
            "Rear/top mesh X-range with minimum vertex-count sanity check",
            "medium" if collar_w else "low",
            "" if collar_w else "Not detected reliably from exterior mesh.",
        ),
    ]

    return Dimensions(
        length_mm=round(length_mm, 1),
        width_mm=round(width_mm, 1),
        height_mm=round(height_mm, 1),
        heel_height_mm=_fmt(heel_h),
        forefoot_width_mm=_fmt(ff_w),
        sole_thickness_mm=_fmt(sole_t),
        collar_opening_mm=round(collar_w, 1) if collar_w is not None else None,
        heel_width_mm=round(heel_w, 1) if heel_w is not None else None,
        vertex_count=len(verts),
        face_count=len(faces) if faces is not None else 0,
        axis_map={"length": length_axis, "width": width_axis, "height": height_axis},
        measurements=measurements,
    )
