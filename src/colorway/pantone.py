from __future__ import annotations
import json
import math
from pathlib import Path
from functools import lru_cache
from typing import TypedDict

_DATA_PATH = Path(__file__).parent.parent.parent / "data" / "pantone_tcx.json"


class PantoneMatch(TypedDict):
    name: str
    hex: str
    delta_e: float
    approximate: bool


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_lab(r: int, g: int, b: int) -> tuple[float, float, float]:
    # sRGB → linear → XYZ D65 → Lab
    def linearize(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rl, gl, bl = linearize(r), linearize(g), linearize(b)
    x = rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375
    y = rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750
    z = rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    xn, yn, zn = 0.95047, 1.00000, 1.08883
    fx, fy, fz = f(x / xn), f(y / yn), f(z / zn)
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    b_val = 200 * (fy - fz)
    return L, a, b_val


def _delta_e_cie2000(lab1: tuple, lab2: tuple) -> float:
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    kL = kC = kH = 1.0

    C1 = math.sqrt(a1 ** 2 + b1 ** 2)
    C2 = math.sqrt(a2 ** 2 + b2 ** 2)
    Cb = (C1 + C2) / 2
    Cb7 = Cb ** 7
    G = 0.5 * (1 - math.sqrt(Cb7 / (Cb7 + 25 ** 7)))
    a1p = a1 * (1 + G)
    a2p = a2 * (1 + G)
    C1p = math.sqrt(a1p ** 2 + b1 ** 2)
    C2p = math.sqrt(a2p ** 2 + b2 ** 2)

    def hprime(a: float, b: float) -> float:
        if a == 0 and b == 0:
            return 0
        h = math.degrees(math.atan2(b, a)) % 360
        return h

    h1p = hprime(a1p, b1)
    h2p = hprime(a2p, b2)

    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360

    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))

    Lbp = (L1 + L2) / 2
    Cbp = (C1p + C2p) / 2
    if C1p * C2p == 0:
        Hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        Hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        Hbp = (h1p + h2p + 360) / 2
    else:
        Hbp = (h1p + h2p - 360) / 2

    T = (1
         - 0.17 * math.cos(math.radians(Hbp - 30))
         + 0.24 * math.cos(math.radians(2 * Hbp))
         + 0.32 * math.cos(math.radians(3 * Hbp + 6))
         - 0.20 * math.cos(math.radians(4 * Hbp - 63)))

    SL = 1 + 0.015 * (Lbp - 50) ** 2 / math.sqrt(20 + (Lbp - 50) ** 2)
    SC = 1 + 0.045 * Cbp
    SH = 1 + 0.015 * Cbp * T

    Cbp7 = Cbp ** 7
    RC = 2 * math.sqrt(Cbp7 / (Cbp7 + 25 ** 7))
    d_theta = 30 * math.exp(-((Hbp - 275) / 25) ** 2)
    RT = -math.sin(math.radians(2 * d_theta)) * RC

    return math.sqrt(
        (dLp / (kL * SL)) ** 2
        + (dCp / (kC * SC)) ** 2
        + (dHp / (kH * SH)) ** 2
        + RT * (dCp / (kC * SC)) * (dHp / (kH * SH))
    )


@lru_cache(maxsize=1)
def _load_library() -> list[dict]:
    data = json.loads(_DATA_PATH.read_text())
    result = []
    for entry in data:
        try:
            rgb = _hex_to_rgb(entry["hex"])
            lab = _rgb_to_lab(*rgb)
            result.append({"name": entry["name"], "hex": entry["hex"], "lab": lab})
        except (KeyError, ValueError):
            continue
    return result


def nearest_pantone(rgb: tuple[int, int, int]) -> PantoneMatch:
    lab = _rgb_to_lab(*rgb)
    library = _load_library()
    best = min(library, key=lambda e: _delta_e_cie2000(lab, e["lab"]))
    de = _delta_e_cie2000(lab, best["lab"])
    return PantoneMatch(
        name=best["name"],
        hex=best["hex"],
        delta_e=round(de, 2),
        approximate=de > 8.0,
    )
