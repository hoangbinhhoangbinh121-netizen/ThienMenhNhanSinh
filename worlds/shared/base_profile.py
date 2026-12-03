"""World Profile: khai báo dữ liệu thuần của một thế giới + adapter hành vi.

Mọi hệ thống (mô phỏng, kinh tế, UI, kế thừa) chỉ làm việc qua ``WorldProfile`` và
``WorldAdapter`` – không bao giờ rẽ nhánh ``if world == ...``.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

from character.models import BASE_STATS, YEAR_SECONDS, CharacterState
from worlds.shared.item_ids import make_item_id, slugify


@dataclass(frozen=True)
class Realm:
    key: str
    name: str
    rank: int
    lifespan_years: int = 0
    minor_stages: int = 1
    difficulty: float = 1.0


@dataclass(frozen=True)
class PowerSystem:
    key: str
    name: str
    realms: tuple[Realm, ...]
    resources: tuple[str, ...] = ()
    description: str = ""

    @property
    def max_rank(self) -> int:
        return len(self.realms) - 1

    def realm_by_rank(self, rank: int) -> Realm:
        return self.realms[max(0, min(rank, self.max_rank))]

    def realm_by_key(self, key: str) -> Realm | None:
        return next((r for r in self.realms if r.key == key), None)


@dataclass(frozen=True)
class Currency:
    key: str
    name: str
    value: int  # quy đổi ra đơn vị nhỏ nhất của thế giới đó (đơn vị nhỏ nhất = 1)
    kind: str = "coin"  # coin | paper | resource


@dataclass(frozen=True)
class ItemCategory:
    key: str
    name: str


@dataclass(frozen=True)
class ItemDef:
    key: str
    name: str
    category: str
    grade: int = 0
    value: int = 0
    description: str = ""
    stackable: bool = True


@dataclass(frozen=True)
class Profession:
    key: str
    name: str
    description: str = ""


@dataclass(frozen=True)
class Race:
    key: str
    name: str
    lifespan_mod: float = 1.0
    stat_mods: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Identity:
    key: str
    name: str
    weight: int = 10
    wealth: int = 1  # 0..5
    description: str = ""


@dataclass(frozen=True)
class FactionTier:
    key: str
    name: str
    rank: int


@dataclass(frozen=True)
class LifespanRule:
    base_years: int = 70
    max_age_years: int = 110  # trần tuổi thọ khi không có cảnh giới
    note: str = ""


@dataclass(frozen=True)
class WorldProfile:
    world_id: int
    key: str
    version: int
    name: str
    han_name: str
    tagline: str
    tier: int
    sim_cost: int  # chi phí Linh Thạch Ngoại Giới (đơn vị chuẩn hoá = Hạ phẩm)
    power_family: str
    power_system: PowerSystem | None
    currencies: tuple[Currency, ...]
    item_grades: tuple[str, ...]
    item_categories: tuple[ItemCategory, ...]
    items: tuple[ItemDef, ...]
    professions: tuple[Profession, ...]
    races: tuple[Race, ...]
    identities: tuple[Identity, ...]
    eras: tuple[str, ...]
    faction_tiers: tuple[FactionTier, ...]
    regions: tuple[str, ...]
    tech_grades: tuple[str, ...]
    special_stats: dict[str, str] = field(default_factory=dict)
    resources: tuple[str, ...] = ()
    rules: dict[str, Any] = field(default_factory=dict)
    lifespan: LifespanRule = LifespanRule()
    combat_system: str = ""
    survival_system: str = ""
    death_conditions: tuple[str, ...] = ()
    ending_types: tuple[str, ...] = ()
    loadout_cap: int = 2
    cross_world_export: bool = True
    accepts_overrides: dict[str, str] = field(default_factory=dict)  # family -> level
    max_import_grade_ratio: float = 1.0
    extra: dict[str, Any] = field(default_factory=dict)

    # ---- tra cứu --------------------------------------------------------
    @property
    def base_currency(self) -> Currency:
        return min((c for c in self.currencies if c.kind != "resource"), key=lambda c: c.value)

    def currency(self, key: str) -> Currency | None:
        return next((c for c in self.currencies if c.key == key), None)

    def category(self, key_or_name: str) -> ItemCategory | None:
        s = slugify(key_or_name)
        return next((c for c in self.categories_iter() if c.key == s or slugify(c.name) == s), None)

    def categories_iter(self):
        return iter(self.item_categories)

    def race(self, key: str) -> Race | None:
        return next((r for r in self.races if r.key == key), None)

    def item_def(self, key: str) -> ItemDef | None:
        return next((i for i in self.items if i.key == key), None)

    def item_id(self, local_key: str) -> str:
        return make_item_id(self.key, local_key)

    def all_stats(self) -> dict[str, str]:
        return {**BASE_STATS, **self.special_stats}

    def total_value(self, wealth: dict[str, int]) -> int:
        tot = 0
        for k, amt in wealth.items():
            c = self.currency(k)
            if c and c.kind != "resource":
                tot += c.value * amt
        return tot

    def vocabulary(self) -> set[str]:
        """Thuật ngữ đặc trưng (Lore Validator): tên cảnh giới + chỉ số đặc thù."""
        v: set[str] = set()
        if self.power_system:
            v |= {r.name for r in self.power_system.realms}
        v |= set(self.special_stats.values())
        return v

    def fingerprint(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


# ─────────────────────────── helpers dựng profile ────────────────────────────
def make_realms(spec: Sequence[tuple[str, int]], minor: int = 9, step: float = 0.12) -> tuple[Realm, ...]:
    return tuple(
        Realm(slugify(name), name, i, life, minor, round(1.0 + step * i, 2)) for i, (name, life) in enumerate(spec)
    )


def make_currencies(spec: Sequence[tuple[str, int]], kind: str = "coin") -> tuple[Currency, ...]:
    return tuple(Currency(slugify(n), n, v, kind) for n, v in spec)


def make_categories(names: str) -> tuple[ItemCategory, ...]:
    return tuple(ItemCategory(slugify(n), n) for n in names.split("|"))


def make_professions(names: str) -> tuple[Profession, ...]:
    return tuple(Profession(slugify(n), n) for n in names.split("|"))


def make_races(spec: Sequence[tuple[str, float]]) -> tuple[Race, ...]:
    return tuple(Race(slugify(n), n, m) for n, m in spec)


def make_identities(spec: Sequence[tuple[str, int, int]]) -> tuple[Identity, ...]:
    return tuple(Identity(slugify(n), n, w, wealth) for n, w, wealth in spec)


def make_tiers(names: str) -> tuple[FactionTier, ...]:
    return tuple(FactionTier(slugify(n), n, i) for i, n in enumerate(names.split("|")))


def make_items(world_key: str, spec: Sequence[tuple[str, str, int, int]]) -> tuple[ItemDef, ...]:
    """spec = (tên, category_name, grade, value)"""
    return tuple(ItemDef(slugify(n), n, slugify(c), g, v) for n, c, g, v in spec)


# ─────────────────────────────── Adapter ─────────────────────────────────────
class WorldAdapter:
    """Hành vi mặc định; mỗi thế giới có thể kế thừa để ghi đè."""

    def __init__(self, profile: WorldProfile):
        self.profile = profile

    # --- tuổi thọ / tử vong
    def lifespan_years(self, race_key: str, realm_rank: int) -> int:
        p = self.profile
        race = p.race(race_key)
        base = p.lifespan.base_years * (race.lifespan_mod if race else 1.0)
        bonus = p.power_system.realm_by_rank(realm_rank).lifespan_years if p.power_system else 0
        return int(max(base, bonus))

    def baseline_hazard(self, age_years: int, lifespan_years: int) -> float:
        """Xác suất tử vong tự nhiên mỗi năm (bệnh tật, già yếu)."""
        if age_years >= lifespan_years:
            return 1.0
        frac = age_years / max(lifespan_years, 1)
        return 0.002 + max(0.0, frac - 0.7) * 0.25

    # --- tiến triển sức mạnh
    def roll_special_stats(self, rng: random.Random) -> dict[str, int]:
        return {k: max(5, min(95, int(rng.gauss(45, 14)))) for k in self.profile.special_stats}

    def roll_special(self, rng: random.Random) -> tuple[dict[str, int], list[dict[str, Any]]]:
        """Chỉ số đặc thù + đặc tính (linh căn, nguyên tố...) sinh lúc tạo nhân vật."""
        return self.roll_special_stats(rng), []

    def starting_rank(self, identity_key: str, rng: random.Random) -> int:
        return 0

    def breakthrough_chance(self, c: CharacterState) -> float:
        ps = self.profile.power_system
        if not ps:
            return 0.0
        realm = ps.realm_by_rank(c.realm_rank)
        base = 0.6 / realm.difficulty
        skill = (c.stats.get("ngo_tinh", 50) + c.stats.get("tam_canh", 50) + c.stats.get("khi_van", 50)) / 300
        return max(0.02, min(0.92, base * (0.6 + skill)))

    def item_grade_cap(self, c: CharacterState) -> int:
        top = max(len(self.profile.item_grades) - 1, 0)
        return min(top, 1 + c.realm_rank // 2 + (1 if c.luck >= 80 else 0))

    def tech_grade_cap(self, c: CharacterState) -> int:
        top = max(len(self.profile.tech_grades) - 1, 0)
        return min(top, c.realm_rank // 2 + (1 if c.luck >= 75 else 0))

    # --- hiển thị (UI dùng chung, nội dung theo thế giới)
    def format_realm(self, rank: int, stage: int = 1) -> str:
        ps = self.profile.power_system
        if not ps:
            return "Phàm nhân"
        r = ps.realm_by_rank(rank)
        return f"{r.name} · tầng {stage}" if r.minor_stages > 1 else r.name

    def format_wealth(self, wealth: dict[str, int]) -> str:
        parts = []
        for c in sorted(self.profile.currencies, key=lambda c: -c.value):
            n = wealth.get(c.key, 0)
            if n:
                parts.append(f"{n:,} {c.name}")
        return " · ".join(parts) or "Không có gì"

    def status_fields(self, c: CharacterState) -> list[tuple[str, str]]:
        names = self.profile.all_stats()
        stats = " · ".join(f"{names[k]} {v}" for k, v in c.stats.items() if k in names)
        return [("Cảnh giới", self.format_realm(c.realm_rank, c.realm_stage)), ("Chỉ số", stats or "—")]

    def make_change(self, base_amount: int) -> dict[str, int]:
        """Đổi số tiền (đơn vị nhỏ nhất) thành các loại tiền của thế giới."""
        out: dict[str, int] = {}
        for cur in sorted((c for c in self.profile.currencies if c.kind == "coin"), key=lambda c: -c.value):
            n, base_amount = divmod(base_amount, cur.value)
            if n:
                out[cur.key] = n
        return out


def years_to_seconds(years: float) -> int:
    return int(years * YEAR_SECONDS)
