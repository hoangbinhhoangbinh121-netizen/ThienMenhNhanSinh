"""Inheritance Loadout: bộ truyền thừa mang vào nhân sinh mới (qua Compatibility Engine)."""
from __future__ import annotations

from dataclasses import dataclass

from database.db import Database
from economy.pricing import PricingService
from inheritance.library import TABLES, LibraryService
from worlds.shared.compatibility import CompatibilityEngine, CompatResult, Level
from worlds.shared.world_registry import WorldRegistry


class LoadoutError(Exception):
    pass


@dataclass
class LoadoutEntry:
    table: str
    asset: dict
    compat: CompatResult


class LoadoutService:
    def __init__(self, db: Database, lib: LibraryService, registry: WorldRegistry, pricing: PricingService, compat: CompatibilityEngine):
        self.db, self.lib, self.registry, self.pricing, self.compat = db, lib, registry, pricing, compat

    async def list(self, user_id: int) -> list[tuple[str, dict]]:
        rows = await self.db.fetch("SELECT asset_table, asset_uid FROM inheritance_loadouts WHERE user_id=$1 ORDER BY added_at", user_id)
        out = []
        for r in rows:
            a = await self.lib.get(user_id, r["asset_table"], str(r["asset_uid"]))
            if a and a["status"] == "owned":
                out.append((r["asset_table"], a))
        return out

    async def add(self, user_id: int, table: str, asset_uid: str, max_slots: int = 5) -> None:
        if table not in TABLES:
            raise LoadoutError("Kho không hợp lệ")
        a = await self.lib.get(user_id, table, asset_uid)
        if not a or a["status"] != "owned":
            raise LoadoutError("Tài sản không tồn tại hoặc đang không khả dụng.")
        if not a["cross_world"]:
            raise LoadoutError("Tài sản này bị khoá, không thể mang đi.")
        n = await self.db.fetchval("SELECT count(*) FROM inheritance_loadouts WHERE user_id=$1", user_id)
        if n >= max_slots:
            raise LoadoutError(f"Bộ truyền thừa đã đầy ({max_slots}).")
        await self.db.execute("INSERT INTO inheritance_loadouts(user_id, asset_table, asset_uid) VALUES($1,$2,$3) ON CONFLICT DO NOTHING", user_id, table, asset_uid)

    async def remove(self, user_id: int, asset_uid: str) -> bool:
        return (await self.db.execute("DELETE FROM inheritance_loadouts WHERE user_id=$1 AND asset_uid=$2", user_id, asset_uid)).endswith("1")

    async def clear(self, user_id: int) -> None:
        await self.db.execute("DELETE FROM inheritance_loadouts WHERE user_id=$1", user_id)

    async def plan(self, user_id: int, world_key: str, difficulty: str) -> tuple[list[LoadoutEntry], list[str]]:
        """Đánh giá bộ truyền thừa với thế giới đích. Trả (entries, cảnh báo)."""
        slots = self.pricing.loadout_slots(world_key, difficulty)
        target = self.registry.get(world_key).profile
        entries, warns = [], []
        items = await self.list(user_id)
        for i, (table, a) in enumerate(items):
            if i >= slots:
                warns.append(f"«{a['name']}» không được mang theo (giới hạn {slots} suất).")
                continue
            res = self.compat.evaluate(self.lib.descriptor(a), target)
            if res.level == Level.NONE:
                warns.append(f"«{a['name']}»: {res.label}. {res.reasons[-1] if res.reasons else ''}")
                continue
            entries.append(LoadoutEntry(table, a, res))
        return entries, warns
