"""ID vật phẩm/công pháp luôn gắn nguồn gốc thế giới: ``<world_key>:<local_key>``."""
from __future__ import annotations

import re
import unicodedata

_FULL = re.compile(r"^([a-z0-9_]{1,32}):([a-z0-9_]{1,80})$")


def slugify(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text[:64] or "x"


def make_item_id(world_key: str, local_key: str) -> str:
    wid = f"{world_key}:{local_key}"
    if not _FULL.match(wid):
        raise ValueError(f"item id không hợp lệ: {wid!r}")
    return wid


def parse_item_id(item_id: str) -> tuple[str, str]:
    m = _FULL.match(item_id or "")
    if not m:
        raise ValueError(f"item id không hợp lệ: {item_id!r}")
    return m.group(1), m.group(2)


def is_valid_item_id(item_id: str) -> bool:
    return bool(_FULL.match(item_id or ""))


def world_of(item_id: str) -> str:
    return parse_item_id(item_id)[0]
