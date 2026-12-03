"""Fate Weaver: các sợi định mệnh được gieo từ lúc sinh, đến tuổi sẽ chín muồi thành biến cố."""
from __future__ import annotations

import random

KINDS = {
    "co_duyen": ("Cơ duyên", "Một cơ duyên hiếm có đang chờ bạn ở đâu đó trên con đường phía trước."),
    "tai_ach": ("Tai ách", "Một tai ách ẩn trong bóng tối, chỉ chờ thời điểm ập đến."),
    "ky_ngo": ("Kỳ ngộ", "Một người xa lạ sẽ xuất hiện và thay đổi hướng đi của cả cuộc đời."),
    "an_oan": ("Ân oán", "Một mối ân oán từ quá khứ của gia tộc sẽ tìm đến bạn."),
    "nhan_duyen": ("Nhân duyên", "Một sợi tơ duyên định mệnh buộc bạn với một người đặc biệt."),
    "thoi_the": ("Thời thế", "Thời thế đổi thay sẽ kéo bạn vào dòng xoáy lớn hơn bản thân."),
}


def generate_threads(rng: random.Random, lifespan_years: int, start_age: int, count: int = 3) -> list[dict]:
    horizon = max(lifespan_years, start_age + 20)
    kinds = rng.sample(list(KINDS), count)
    ages = sorted(rng.sample(range(start_age + 3, min(horizon, start_age + 80)), count))
    out = []
    for i, (kind, age) in enumerate(zip(kinds, ages)):
        out.append({"thread_key": f"{kind}_{i}", "kind": kind, "trigger_age_years": age, "description": KINDS[kind][1]})
    return out


def due_threads(threads: list[dict], age_years: int) -> list[dict]:
    return [t for t in threads if t["status"] == "pending" and t["trigger_age_years"] <= age_years]
