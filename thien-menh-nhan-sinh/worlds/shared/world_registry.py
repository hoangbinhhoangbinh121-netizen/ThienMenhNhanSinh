"""World Registry – nơi duy nhất đăng ký/tra cứu thế giới."""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Iterable

import worlds
from worlds.shared.base_profile import WorldAdapter, WorldProfile
from worlds.shared.item_ids import is_valid_item_id


class WorldProfileError(ValueError):
    pass


@dataclass(frozen=True)
class RegisteredWorld:
    profile: WorldProfile
    adapter: WorldAdapter


def validate_profile(p: WorldProfile) -> list[str]:
    errs: list[str] = []
    if not p.currencies:
        errs.append("thiếu tiền tệ")
    elif p.base_currency.value != 1:
        errs.append("tiền tệ nhỏ nhất phải có value=1")
    if len({c.key for c in p.currencies}) != len(p.currencies):
        errs.append("trùng key tiền tệ")
    if p.power_system:
        ranks = [r.rank for r in p.power_system.realms]
        if ranks != list(range(len(ranks))):
            errs.append("rank cảnh giới phải liên tục từ 0")
    cats = {c.key for c in p.item_categories}
    for it in p.items:
        if it.category not in cats:
            errs.append(f"vật phẩm {it.key} có category lạ {it.category}")
        if it.grade >= len(p.item_grades):
            errs.append(f"vật phẩm {it.key} vượt phẩm cấp")
        if not is_valid_item_id(p.item_id(it.key)):
            errs.append(f"id vật phẩm sai: {it.key}")
    if not p.identities or not p.races or not p.eras or not p.regions:
        errs.append("thiếu identities/races/eras/regions")
    if p.sim_cost <= 0:
        errs.append("sim_cost phải > 0")
    return errs


class WorldRegistry:
    def __init__(self) -> None:
        self._by_key: dict[str, RegisteredWorld] = {}
        self._by_id: dict[int, RegisteredWorld] = {}

    def register(self, profile: WorldProfile, adapter: WorldAdapter | None = None) -> None:
        errs = validate_profile(profile)
        if errs:
            raise WorldProfileError(f"{profile.key}: " + "; ".join(errs))
        if profile.key in self._by_key or profile.world_id in self._by_id:
            raise WorldProfileError(f"thế giới trùng: {profile.key}/{profile.world_id}")
        rw = RegisteredWorld(profile, adapter or WorldAdapter(profile))
        self._by_key[profile.key] = rw
        self._by_id[profile.world_id] = rw

    def discover(self) -> "WorldRegistry":
        """Nạp mọi gói ``worlds.<key>.profile`` (mỗi gói xuất ``PROFILE`` và tuỳ chọn ``Adapter``)."""
        for m in sorted(pkgutil.iter_modules(worlds.__path__), key=lambda m: m.name):
            if m.name == "shared" or not m.ispkg:
                continue
            mod = importlib.import_module(f"worlds.{m.name}.profile")
            adapter_cls = getattr(mod, "Adapter", WorldAdapter)
            self.register(mod.PROFILE, adapter_cls(mod.PROFILE))
        return self

    # ---- tra cứu
    def get(self, key: str) -> RegisteredWorld:
        try:
            return self._by_key[key]
        except KeyError:
            raise WorldProfileError(f"không có thế giới {key!r}") from None

    def by_id(self, world_id: int) -> RegisteredWorld:
        return self._by_id[world_id]

    def has(self, key: str) -> bool:
        return key in self._by_key

    def all(self) -> list[RegisteredWorld]:
        return sorted(self._by_key.values(), key=lambda w: w.profile.world_id)

    def keys(self) -> list[str]:
        return [w.profile.key for w in self.all()]

    def foreign_terms(self, world_key: str) -> set[str]:
        """Thuật ngữ chỉ thuộc thế giới khác (Lore Validator dùng để bắt lẫn lộn)."""
        mine = self.get(world_key).profile.vocabulary()
        out: set[str] = set()
        for w in self.all():
            if w.profile.key != world_key:
                out |= w.profile.vocabulary()
        return {t for t in out - mine if len(t) >= 4}

    def profiles(self) -> Iterable[WorldProfile]:
        return (w.profile for w in self.all())
