from __future__ import annotations

import re

_INJECTION = re.compile(r"(ignore (all )?(previous|above) instructions|bỏ qua (mọi )?(chỉ dẫn|hướng dẫn|quy tắc)|system prompt|you are now|</?system>|```)", re.I)
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_free_text(text: str, max_len: int = 300) -> str:
    """Làm sạch hành động tự do của người chơi trước khi đưa vào prompt AI."""
    t = _CTRL.sub("", text or "").strip()
    t = _INJECTION.sub("…", t)
    t = re.sub(r"\s+", " ", t)
    return t[:max_len]
