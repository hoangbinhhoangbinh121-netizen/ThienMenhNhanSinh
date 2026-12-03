"""Bảng giá mô phỏng + độ khó. Có thể ghi đè bằng cấu hình quản trị (config_overrides)."""
from __future__ import annotations

from dataclasses import dataclass

from worlds.shared.world_registry import WorldRegistry


@dataclass(frozen=True)
class Difficulty:
    key: str
    name: str
    cost_mult: float
    loadout_slots: int
    reward_mult: float
    risk_mult: float
    stat_bonus: int


DIFFICULTIES: dict[str, Difficulty] = {d.key: d for d in (
    Difficulty("de", "Dễ", 1.25, 3, 0.8, 0.6, 8),
    Difficulty("thuong", "Thường", 1.0, 2, 1.0, 1.0, 0),
    Difficulty("kho", "Khó", 0.9, 1, 1.3, 1.3, -4),
    Difficulty("dia_nguc", "Địa ngục", 0.8, 0, 1.6, 1.7, -8),
)}

FORM_SURCHARGE = {"random": 0.0, "with_memory": 0.10, "with_talent": 0.20, "other_era": 0.0, "other_world": 0.0, "with_legacy": 0.0}


class PricingService:
    def __init__(self, registry: WorldRegistry):
        self.registry = registry
        self.overrides: dict[str, int] = {}  # world_key -> chi phí cơ bản

    def base_cost(self, world_key: str) -> int:
        return self.overrides.get(world_key, self.registry.get(world_key).profile.sim_cost)

    def cost(self, world_key: str, difficulty: str, form: str = "random") -> int:
        d = DIFFICULTIES[difficulty]
        return max(1, round(self.base_cost(world_key) * d.cost_mult * (1 + FORM_SURCHARGE.get(form, 0.0))))

    def set_override(self, world_key: str, cost: int | None) -> None:
        self.registry.get(world_key)
        if cost is None:
            self.overrides.pop(world_key, None)
        else:
            if cost <= 0:
                raise ValueError("Chi phí phải > 0")
            self.overrides[world_key] = cost

    def loadout_slots(self, world_key: str, difficulty: str) -> int:
        return min(self.registry.get(world_key).profile.loadout_cap, DIFFICULTIES[difficulty].loadout_slots)
