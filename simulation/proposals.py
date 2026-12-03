"""Kết quả đã được Simulation Engine kiểm duyệt (khác với đề xuất thô của AI)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ValidatedOutcome:
    narrative: str = ""
    time_cost_seconds: int = 0
    risk: float = 0.0
    death_cause: str | None = None
    stat_deltas: dict[str, int] = field(default_factory=dict)
    progress_delta: float = 0.0
    breakthrough_attempt: bool = False
    wealth_deltas: dict[str, int] = field(default_factory=dict)
    items_gained: list[dict[str, Any]] = field(default_factory=list)
    items_lost: list[dict[str, Any]] = field(default_factory=list)
    techniques: list[dict[str, Any]] = field(default_factory=list)
    npc_changes: list[dict[str, Any]] = field(default_factory=list)
    new_npcs: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    memory: str = ""
    location: str | None = None
    profession: str | None = None
    choices: list[dict[str, str]] = field(default_factory=list)
    rejections: list[str] = field(default_factory=list)  # phần đề xuất bị từ chối/cắt bớt
    lore_conflicts: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items() if k not in ("narrative", "choices", "memory")}
        return d
