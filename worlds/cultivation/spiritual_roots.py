"""Linh căn của Tu Tiên Giới."""
from __future__ import annotations

import random

ELEMENTS = ("Kim", "Mộc", "Thủy", "Hỏa", "Thổ")
VARIANTS = ("Lôi", "Băng", "Phong")
_COUNT_W = {1: 3, 2: 12, 3: 30, 4: 30, 5: 25}
_COUNT_STAT = {1: 90, 2: 75, 3: 55, 4: 38, 5: 25}
_COUNT_NAME = {1: "Thiên linh căn", 2: "Song linh căn", 3: "Tam linh căn", 4: "Tứ linh căn", 5: "Ngũ linh căn (ngụy)"}


def roll_root(rng: random.Random) -> dict:
    n = rng.choices(list(_COUNT_W), weights=list(_COUNT_W.values()))[0]
    elems = rng.sample(ELEMENTS, n)
    variant = None
    if n <= 2 and rng.random() < 0.15:
        variant = rng.choice(VARIANTS)
        elems = [variant] + elems[: max(0, n - 1)] if n > 1 else [variant]
    purity = max(10, min(100, int(rng.gauss(60, 18))))
    stat = max(5, min(98, _COUNT_STAT[n] + (purity - 60) // 5 + (6 if variant else 0)))
    return {"kind": "linh_can", "key": f"linh_can_{n}", "name": _COUNT_NAME[n] + (" biến dị" if variant else ""),
            "elements": elems, "purity": purity, "stat": stat}
