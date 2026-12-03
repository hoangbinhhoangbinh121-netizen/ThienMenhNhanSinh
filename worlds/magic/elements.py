"""Hệ nguyên tố của Ma Pháp Giới."""
from __future__ import annotations

import random

ELEMENTS = {"Hỏa": 14, "Thủy": 14, "Phong": 14, "Thổ": 14, "Lôi": 8, "Băng": 8, "Ánh Sáng": 6, "Bóng Tối": 6, "Không Gian": 1, "Thời Gian": 1}


def roll_affinity(rng: random.Random) -> dict:
    names = list(ELEMENTS)
    w = list(ELEMENTS.values())
    primary = rng.choices(names, weights=w)[0]
    secondary = []
    for _ in range(rng.choice([0, 0, 1, 1, 2])):
        e = rng.choices(names, weights=w)[0]
        if e != primary and e not in secondary:
            secondary.append(e)
    rare = primary in ("Không Gian", "Thời Gian")
    strength = max(10, min(100, int(rng.gauss(55, 18)) + (10 if rare else 0)))
    return {"kind": "element", "key": f"nguyen_to_{primary}", "name": f"Thân hòa {primary}", "primary": primary,
            "secondary": secondary, "strength": strength}
