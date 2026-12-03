"""NPC Brain: NPC học tập, tu luyện, di chuyển, đổi thế lực, già đi và qua đời theo thời gian – độc lập với người chơi."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from character.models import YEAR_SECONDS
from worlds.shared.world_registry import WorldRegistry


@dataclass
class NpcSnapshot:
    npc_id: str
    name: str
    born_seconds: int
    lifespan_seconds: int
    alive: bool
    realm_rank: int
    race: str
    faction_key: str | None
    location: str
    goals: list[str] = field(default_factory=list)


@dataclass
class NpcUpdate:
    npc_id: str
    died: str | None = None
    died_seconds: int | None = None
    realm_rank: int | None = None
    faction_key: str | None = None
    clear_faction: bool = False
    location: str | None = None
    notes: list[str] = field(default_factory=list)


class NPCBrain:
    def __init__(self, registry: WorldRegistry):
        self.registry = registry

    def tick(self, world_key: str, npcs: list[NpcSnapshot], from_s: int, to_s: int, rng: random.Random,
             faction_keys: list[str]) -> list[NpcUpdate]:
        rw = self.registry.get(world_key)
        p, adapter = rw.profile, rw.adapter
        years = (to_s - from_s) / YEAR_SECONDS
        out: list[NpcUpdate] = []
        if years <= 0:
            return out
        for n in npcs:
            if not n.alive:
                continue
            u = NpcUpdate(n.npc_id)
            end_age_s = to_s - n.born_seconds
            # 1) tuổi thọ / bệnh tật
            if end_age_s >= n.lifespan_seconds:
                u.died, u.died_seconds = "Hết tuổi thọ", n.born_seconds + n.lifespan_seconds
                u.notes.append(f"{n.name} qua đời vì hết tuổi thọ.")
                out.append(u)
                continue
            age_y = int(end_age_s // YEAR_SECONDS)
            h = adapter.baseline_hazard(age_y, int(n.lifespan_seconds // YEAR_SECONDS))
            if rng.random() < 1 - (1 - min(h, 0.95)) ** years:
                u.died, u.died_seconds = rng.choice(["Bệnh nặng", "Tai nạn"]), to_s
                u.notes.append(f"{n.name} qua đời ({u.died.lower()}).")
                out.append(u)
                continue
            # 2) phát triển sức mạnh
            ps = p.power_system
            if ps and 12 <= age_y <= n.lifespan_seconds // YEAR_SECONDS * 0.7 and n.realm_rank < ps.max_rank:
                if rng.random() < min(0.9, 0.04 * years / (1 + n.realm_rank * 0.6)):
                    u.realm_rank = n.realm_rank + 1
                    u.notes.append(f"{n.name} đột phá lên {ps.realm_by_rank(u.realm_rank).name}.")
            # 3) di chuyển
            if rng.random() < min(0.8, 0.10 * years):
                u.location = rng.choice(p.regions)
                if u.location != n.location:
                    u.notes.append(f"{n.name} chuyển tới {u.location}.")
            # 4) thế lực
            if faction_keys:
                if n.faction_key is None and rng.random() < min(0.6, 0.05 * years):
                    u.faction_key = rng.choice(faction_keys)
                    u.notes.append(f"{n.name} gia nhập một thế lực.")
                elif n.faction_key and rng.random() < min(0.4, 0.03 * years):
                    u.clear_faction = True
                    u.notes.append(f"{n.name} rời khỏi thế lực.")
            if u.notes or u.realm_rank is not None or u.location:
                out.append(u)
        return out
