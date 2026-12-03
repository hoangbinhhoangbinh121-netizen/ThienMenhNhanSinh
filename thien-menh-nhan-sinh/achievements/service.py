from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Achievement:
    key: str
    name: str
    description: str
    reward: int  # Hạ phẩm Linh Thạch
    title: str | None = None


ACHIEVEMENTS: dict[str, Achievement] = {a.key: a for a in (
    Achievement("first_life", "Bước chân vào luân hồi", "Hoàn thành nhân sinh đầu tiên (≥ 10 lượt).", 50, "Người Lữ Hành"),
    Achievement("seasoned", "Trải đời", "Đi qua ít nhất 50 lượt trong một nhân sinh.", 100),
    Achievement("lived_long", "Thọ tinh", "Sống đến 60 tuổi trở lên.", 100, "Thọ Tinh"),
    Achievement("power_half", "Đăng đường nhập thất", "Đạt nửa chặng hệ sức mạnh của thế giới.", 200),
    Achievement("power_top", "Chí tôn", "Đạt cảnh giới tối cao của một thế giới.", 1000, "Chí Tôn"),
    Achievement("collector", "Tàng thư lắm lối", "Lĩnh ngộ từ 3 công pháp/kỹ năng trong một đời.", 80),
    Achievement("multiworld", "Lữ khách vạn giới", "Trải nghiệm nhân sinh ở 3 thế giới khác nhau.", 300, "Vạn Giới Hành Giả"),
)}


def evaluate(*, turns: int, age_years: int, realm_rank: int, max_rank: int, techniques: int, distinct_worlds: int,
             min_turns: int = 10) -> list[str]:
    if turns < min_turns:
        return []
    got = ["first_life"]
    if turns >= 50:
        got.append("seasoned")
    if age_years >= 60:
        got.append("lived_long")
    if max_rank and realm_rank >= max_rank / 2 and realm_rank > 0:
        got.append("power_half")
    if max_rank and realm_rank >= max_rank:
        got.append("power_top")
    if techniques >= 3:
        got.append("collector")
    if distinct_worlds >= 3:
        got.append("multiworld")
    return got
