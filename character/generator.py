"""Tạo nhân sinh (bước 5.1): era → chủng tộc → thân phận → thiên phú → tính cách → gia đình → NPC ban đầu → thế lực → định mệnh."""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any

from character.models import BASE_STATS, YEAR_SECONDS
from character.namegen import make_faction_name, make_name
from economy.pricing import DIFFICULTIES
from fate.engine import generate_threads
from worlds.shared.item_ids import slugify
from worlds.shared.world_registry import WorldRegistry

TALENTS = [  # key, tên, mods, trọng số, loại
    ("ngo_tinh_sieu_quan", "Ngộ tính siêu quần", {"ngo_tinh": 12}, 6, "talent"),
    ("than_the_cuong_trang", "Thân thể cường tráng", {"the_chat": 10}, 12, "talent"),
    ("tri_nho_phi_pham", "Trí nhớ phi phàm", {"tri_tue": 10}, 12, "talent"),
    ("tam_tinh_nhu_nuoc", "Tâm tĩnh như nước", {"tam_canh": 10}, 10, "talent"),
    ("van_may_hon_nguoi", "Vận may hơn người", {"khi_van": 12}, 5, "talent"),
    ("dung_mao_xuat_chung", "Dung mạo xuất chúng", {"mi_luc": 12}, 12, "talent"),
    ("y_chi_kien_dinh", "Ý chí kiên định", {"y_chi": 10}, 12, "talent"),
    ("linh_hon_manh_me", "Linh hồn mạnh mẽ", {"tinh_than": 10}, 10, "talent"),
    ("bach_chiet_bat_nao", "Bách chiết bất nao", {"y_chi": 6, "tam_canh": 6}, 6, "talent"),
    ("tai_hoa_xuat_chung", "Tài hoa xuất chúng", {"tri_tue": 6, "ngo_tinh": 6}, 5, "talent"),
    ("benh_tat_tu_nho", "Bệnh tật từ nhỏ", {"the_chat": -10}, 6, "flaw"),
    ("tam_tinh_bat_on", "Tâm tính bất ổn", {"tam_canh": -9}, 6, "flaw"),
    ("van_xui_deo_dang", "Vận xui đeo bám", {"khi_van": -12}, 5, "flaw"),
]
PERSONALITY = ["Điềm đạm", "Nóng nảy", "Cẩn trọng", "Liều lĩnh", "Nhân hậu", "Đa nghi", "Tham vọng", "Ôn hòa", "Cố chấp", "Lạc quan", "Trầm lặng", "Hào sảng", "Ghi thù", "Trọng nghĩa"]
GOALS = ["làm giàu", "báo thù", "tìm kiếm sức mạnh", "bảo vệ gia đình", "đạt danh vọng", "tìm lại người thân", "khám phá bí ẩn", "sống bình yên", "vươn lên đỉnh cao"]
WEALTH_BASE = [20, 200, 2_000, 20_000, 200_000, 2_000_000]


@dataclass
class NewLife:
    world_key: str
    difficulty: str
    era: str
    era_start_year: int
    seed: int
    start_age_years: int
    character: dict[str, Any]
    npcs: list[dict[str, Any]] = field(default_factory=list)
    factions: list[dict[str, Any]] = field(default_factory=list)
    fate: list[dict[str, Any]] = field(default_factory=list)
    inventory: list[dict[str, Any]] = field(default_factory=list)
    family_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "NewLife":
        return NewLife(**d)


def _clamp(v: float, lo: int = 3, hi: int = 95) -> int:
    return max(lo, min(hi, int(v)))


class CharacterGenerator:
    def __init__(self, registry: WorldRegistry):
        self.registry = registry

    def roll(self, world_key: str, difficulty: str, *, era: str | None = None, race: str | None = None,
             identity: str | None = None, seed: int | None = None) -> NewLife:
        rw = self.registry.get(world_key)
        p, adapter = rw.profile, rw.adapter
        diff = DIFFICULTIES[difficulty]
        seed = seed if seed is not None else random.SystemRandom().randrange(1, 2**62)
        rng = random.Random(seed)

        era = era if era in p.eras else rng.choice(p.eras)
        race_obj = p.race(slugify(race)) if race else None
        race_obj = race_obj or rng.choices(p.races, weights=[3 if r.lifespan_mod <= 1.0 else 1 for r in p.races])[0]
        ident = next((i for i in p.identities if i.key == slugify(identity or "")), None) \
            or rng.choices(p.identities, weights=[i.weight for i in p.identities])[0]
        gender = rng.choice(["nam", "nữ"])
        name = make_name(rng, world_key, gender)
        start_age = rng.randint(*p.rules.get("start_age", (6, 8)))

        # chỉ số cơ bản
        stats = {k: _clamp(rng.gauss(40 + diff.stat_bonus // 2, 12)) for k in BASE_STATS}
        for k, v in race_obj.stat_mods.items():
            stats[k] = _clamp(stats.get(k, 40) + v)
        if ident.wealth >= 4:
            stats["mi_luc"] = _clamp(stats["mi_luc"] + 5)
        if ident.wealth == 0:
            stats["y_chi"] = _clamp(stats["y_chi"] + 8)
            stats["the_chat"] = _clamp(stats["the_chat"] + 3)

        # chỉ số đặc thù + đặc tính của thế giới
        special, traits = adapter.roll_special(rng)
        stats.update(special)

        # thiên phú & khuyết điểm
        n_talents = 1 + (rng.random() < 0.4) + (rng.random() < 0.1) - (1 if difficulty == "dia_nguc" and rng.random() < 0.5 else 0)
        pool = [t for t in TALENTS if t[4] == "talent"]
        chosen = []
        for _ in range(max(1, n_talents)):
            t = rng.choices(pool, weights=[x[3] for x in pool])[0]
            if t not in chosen:
                chosen.append(t)
        if rng.random() < 0.25 * diff.risk_mult:
            chosen.append(rng.choice([t for t in TALENTS if t[4] == "flaw"]))
        for key, tname, mods, _, kind in chosen:
            for sk, dv in mods.items():
                stats[sk] = _clamp(stats.get(sk, 40) + dv)
            traits.append({"kind": kind, "key": key, "name": tname, "mods": mods})
        personality = rng.sample(PERSONALITY, 3)
        traits.append({"kind": "personality", "key": "tinh_cach", "name": ", ".join(personality), "list": personality})

        lifespan = adapter.lifespan_years(race_obj.key, 0)
        wealth_amount = WEALTH_BASE[ident.wealth] // 10
        character = {
            "name": name, "gender": gender, "race": race_obj.key, "identity": ident.key,
            "location": rng.choice(p.regions), "profession": None, "faction": None,
            "realm_rank": adapter.starting_rank(ident.key, rng), "realm_stage": 1, "progress": 0.0,
            "stats": stats, "wealth": adapter.make_change(wealth_amount), "traits": traits, "lifespan_years": lifespan,
            "backstory": f"{name}, sinh ra là {ident.name} thuộc {race_obj.name} trong {era}.",
        }
        factions = self._factions(rng, p)
        npcs, family_text = self._npcs(rng, p, adapter, race_obj, ident, name, start_age, factions)
        inventory = self._inventory(rng, p)
        fate = generate_threads(rng, lifespan, start_age)
        return NewLife(world_key, difficulty, era, rng.randint(1, 3000), seed, start_age, character, npcs, factions, fate, inventory, family_text)

    # ---- phần phụ
    def _factions(self, rng, p) -> list[dict]:
        out, used = [], set()
        for _ in range(rng.randint(4, 6)):
            tier = rng.choices(p.faction_tiers, weights=[max(1, 6 - t.rank) for t in p.faction_tiers])[0]
            fname = make_faction_name(rng, p.key, tier.name)
            key = slugify(fname)
            if key in used:
                continue
            used.add(key)
            out.append({"faction_key": key, "name": fname, "tier_key": tier.key, "power": 20 + tier.rank * 12 + rng.randint(0, 15)})
        return out

    def _npcs(self, rng, p, adapter, race, ident, pname, start_age, factions) -> tuple[list[dict], str]:
        family_name = pname.split()[0] if p.key in ("mortal", "wuxia", "cultivation", "primordial") else pname.split()[-1]
        npcs: list[dict] = []

        def add(role: str, relation: str, gender: str, age: int, **kw):
            npcs.append({
                "name": kw.pop("name", None) or make_name(rng, p.key, gender), "gender": gender, "race": race.key, "identity": ident.key,
                "role": role, "relation": relation, "age_years": age, "personality": rng.sample(PERSONALITY, 2),
                "goals": [rng.choice(GOALS)], "realm_rank": kw.pop("realm_rank", 0), "faction_key": kw.pop("faction_key", None),
                "affinity": kw.pop("affinity", 0)})

        parts = []
        if ident.key in ("tre_mo_coi", "tre_mo_coi_gioi"):
            add("Người nuôi dưỡng", "người giám hộ", rng.choice(["nam", "nữ"]), start_age + rng.randint(25, 45), affinity=25)
            parts.append("Bạn lớn lên không cha không mẹ, chỉ có một người giám hộ tốt bụng cưu mang.")
        else:
            add("Cha", "cha", "nam", start_age + rng.randint(22, 35), affinity=60)
            add("Mẹ", "mẹ", "nữ", start_age + rng.randint(20, 33), affinity=70)
            for i in range(rng.choice([0, 1, 1, 2])):
                add("Anh chị em", rng.choice(["anh/chị", "em"]), rng.choice(["nam", "nữ"]), max(1, start_age + rng.randint(-4, 5)), affinity=40)
            parts.append(f"Bạn sinh ra trong gia đình họ {family_name}, một gia đình {'khá giả' if ident.wealth >= 3 else 'bình dị' if ident.wealth >= 1 else 'nghèo khó'}.")
        fac = rng.choice(factions)["faction_key"] if factions else None
        add("Người thầy/quý nhân", "người dẫn dắt", rng.choice(["nam", "nữ"]), start_age + rng.randint(20, 50), realm_rank=min(3, getattr(p.power_system, "max_rank", 0)), faction_key=fac, affinity=10)
        add("Bạn thuở nhỏ", "bạn", rng.choice(["nam", "nữ"]), max(1, start_age + rng.randint(-1, 2)), affinity=35)
        add("Đối thủ", "đối thủ", rng.choice(["nam", "nữ"]), max(1, start_age + rng.randint(-1, 3)), affinity=-25)
        return npcs, " ".join(parts)

    def _inventory(self, rng, p) -> list[dict]:
        cheap = sorted([i for i in p.items if i.grade <= 1], key=lambda i: i.value) or sorted(p.items, key=lambda i: i.value)[:1]
        out = []
        for it in rng.sample(cheap, min(len(cheap), rng.randint(1, 2))):
            out.append({"item_id": p.item_id(it.key), "name": it.name, "category": it.category, "grade": it.grade, "quantity": 1, "source": "origin"})
        return out
