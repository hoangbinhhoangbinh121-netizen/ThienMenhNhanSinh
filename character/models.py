"""Mô hình dữ liệu nhân vật dùng chung cho mọi thế giới."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BASE_STATS: dict[str, str] = {
    "the_chat": "Thể chất",
    "tri_tue": "Trí tuệ",
    "ngo_tinh": "Ngộ tính",
    "tam_canh": "Tâm cảnh",
    "khi_van": "Khí vận",
    "mi_luc": "Mị lực",
    "y_chi": "Ý chí",
    "tinh_than": "Tinh thần",
}
STAT_MIN, STAT_MAX = 0, 100
YEAR_SECONDS = 360 * 86400


@dataclass
class CharacterState:
    character_id: str
    lifetime_id: str
    user_id: int
    name: str
    gender: str = "?"
    race: str = ""
    identity: str = ""
    profession: str | None = None
    faction: str | None = None
    location: str = ""
    realm_rank: int = 0
    realm_stage: int = 1
    progress: float = 0.0
    stats: dict[str, int] = field(default_factory=dict)
    wealth: dict[str, int] = field(default_factory=dict)
    traits: list[dict[str, Any]] = field(default_factory=list)
    techniques: list[dict[str, Any]] = field(default_factory=list)
    inventory: list[dict[str, Any]] = field(default_factory=list)
    alive: bool = True
    age_seconds: int = 0
    lifespan_years: int = 70

    @property
    def age_years(self) -> int:
        return self.age_seconds // YEAR_SECONDS

    @property
    def luck(self) -> int:
        return int(self.stats.get("khi_van", 50))
