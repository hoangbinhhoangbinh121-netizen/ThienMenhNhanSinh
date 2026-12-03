"""Linh Thạch Ngoại Giới – mọi giá trị lưu bằng đơn vị chuẩn hoá (Hạ phẩm)."""
from __future__ import annotations

import re

TIER_NAMES = ("Hạ phẩm", "Trung phẩm", "Thượng phẩm", "Cực phẩm")
TIER_VALUES = (1, 100, 10_000, 1_000_000)
_ALIASES = {"ha": 0, "hp": 0, "h": 0, "trung": 1, "tp": 1, "t": 1, "thuong": 2, "thp": 2, "cuc": 3, "cp": 3, "c": 3}


def to_base(amount: int, tier: int = 0) -> int:
    return int(amount) * TIER_VALUES[tier]


def breakdown(base: int) -> list[tuple[str, int]]:
    out = []
    for name, val in reversed(list(zip(TIER_NAMES, TIER_VALUES))):
        n, base = divmod(base, val)
        if n:
            out.append((name, n))
    return out


def format_linh_thach(base: int) -> str:
    if base == 0:
        return "0 Linh Thạch"
    parts = ", ".join(f"{n:,} {name}" for name, n in breakdown(base))
    return f"{parts} (= {base:,} hạ phẩm)" if len(breakdown(base)) > 1 else f"{base:,} Hạ phẩm Linh Thạch"


def parse_amount(text: str) -> int:
    """'500' → 500 hạ phẩm · '5 trung' → 500 · '2cp' → 2.000.000."""
    s = text.strip().lower().replace(".", "").replace(",", "")
    m = re.fullmatch(r"(\d+)\s*([a-z]*)", s)
    if not m:
        raise ValueError(f"Không hiểu số lượng: {text!r}")
    n, suffix = int(m.group(1)), m.group(2)
    if not suffix:
        return n
    key = suffix.replace("pham", "").replace("linh", "").replace("thach", "")
    if key not in _ALIASES:
        raise ValueError(f"Không hiểu đơn vị: {suffix!r}")
    return to_base(n, _ALIASES[key])
