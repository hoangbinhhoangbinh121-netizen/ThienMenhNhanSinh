"""World Event Engine: biến cố thế giới diễn ra độc lập với người chơi."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from character.models import YEAR_SECONDS
from worlds.shared.base_profile import WorldProfile

TEMPLATES = [  # kind, tiêu đề, cần 2 thế lực?, tác động power (a, b)
    ("chien_tranh", "Chiến tranh nổ ra giữa {a} và {b}", True, (-12, -18)),
    ("chinh_bien", "Chính biến tại {a}", False, (-15, 0)),
    ("thien_tai", "Thiên tai giáng xuống {r}", False, (0, 0)),
    ("dai_hoi", "{a} tổ chức đại hội quy tụ nhân tài", False, (6, 0)),
    ("bi_canh", "Bí cảnh xuất hiện tại {r}", False, (0, 0)),
    ("tranh_dau", "{a} và {b} tranh đấu quyền lực", True, (5, -8)),
    ("hung_thinh", "{a} hưng thịnh nhanh chóng", False, (14, 0)),
    ("suy_vong", "{a} suy yếu vì nội đấu", False, (-14, 0)),
    ("doi_trieu", "Quyền lực {a} thay đổi chủ", False, (-8, 0)),
    ("van_minh", "Văn minh phát triển: một phát kiến mới lan rộng tại {r}", False, (0, 0)),
]


@dataclass
class WorldEvent:
    kind: str
    title: str
    game_seconds: int
    faction_a: str | None = None
    faction_b: str | None = None
    region: str | None = None
    power_delta: dict[str, int] = field(default_factory=dict)
    destroyed: list[str] = field(default_factory=list)


class WorldEventEngine:
    def generate(self, profile: WorldProfile, factions: list[dict], from_s: int, to_s: int, rng: random.Random) -> list[WorldEvent]:
        """factions: [{faction_key, name, power}] đang còn sống."""
        years = (to_s - from_s) / YEAR_SECONDS
        if years < 1 / 6:
            return []
        n = min(12, int(rng.gauss(years * 0.5, 0.7) + 0.5)) if years >= 1 else (1 if rng.random() < years * 0.4 else 0)
        n = max(0, n)
        alive = {f["faction_key"]: dict(f) for f in factions}
        events: list[WorldEvent] = []
        for i in range(n):
            t = from_s + int((to_s - from_s) * (i + 1) / (n + 1))
            kind, title, two, (da, db) = rng.choice(TEMPLATES)
            if len(alive) < (2 if two else 1) and kind not in ("thien_tai", "bi_canh", "van_minh"):
                continue
            keys = rng.sample(list(alive), 2 if two else (1 if alive else 0)) if alive else []
            a = alive[keys[0]] if keys else None
            b = alive[keys[1]] if len(keys) > 1 else None
            region = rng.choice(profile.regions)
            ev = WorldEvent(kind, title.format(a=a["name"] if a else "một thế lực", b=b["name"] if b else "một thế lực khác", r=region), t,
                            a["faction_key"] if a else None, b["faction_key"] if b else None, region)
            for f, d in ((a, da), (b, db)):
                if f and d:
                    f["power"] = max(0, min(100, f["power"] + d + rng.randint(-3, 3)))
                    ev.power_delta[f["faction_key"]] = f["power"]
                    if f["power"] <= 0:
                        ev.destroyed.append(f["faction_key"])
                        ev.title += f" – {f['name']} diệt vong"
                        alive.pop(f["faction_key"], None)
            events.append(ev)
        return events
