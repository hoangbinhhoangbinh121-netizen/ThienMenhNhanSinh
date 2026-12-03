"""Legacy Extraction: khi nhân sinh kết thúc, đánh giá tài sản nào còn thu hồi được (đúng một lần, không nhân bản)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from database.db import Database
from simulation.resolver import retention_for
from worlds.shared.world_registry import WorldRegistry


@dataclass
class ExtractionSummary:
    available: int = 0
    unrecoverable: int = 0
    destroyed: int = 0
    returned: int = 0
    lines: list[str] = field(default_factory=list)


class LegacyExtractor:
    def __init__(self, db: Database, registry: WorldRegistry):
        self.db, self.registry = db, registry

    async def extract(self, conn, *, lifetime_id: str, user_id: int, character_id: str, world_key: str, ending: str, eligible: bool) -> ExtractionSummary:
        p = self.registry.get(world_key).profile
        s = ExtractionSummary()
        base = retention_for(ending)
        top_item = max(len(p.item_grades) - 1, 1)
        top_tech = max(len(p.tech_grades) - 1, 1)

        def roll(source_uid: str, grade: int, top: int) -> tuple[bool, float]:
            keep = max(0.2, min(1.0, base - 0.3 * (grade / top)))
            return random.Random(f"{lifetime_id}:{source_uid}").random() < keep, keep

        async def put(source_uid, kind, key, name, grade, max_grade, category, payload, qty, status, keep, cross=True):
            await self.db.execute(
                """INSERT INTO legacy_records(lifetime_id, user_id, source_uid, asset_kind, asset_key, name, world_key, family, grade, max_grade, category,
                                              payload, cross_world, quantity, status, retention)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16) ON CONFLICT (lifetime_id, source_uid) DO NOTHING""",
                lifetime_id, user_id, str(source_uid), kind, key, name, world_key, p.power_family, grade, max_grade, category, payload, cross, qty, status, keep, conn=conn)

        # ── vật phẩm
        inv = await self.db.fetch("SELECT * FROM character_inventory WHERE character_id=$1", character_id, conn=conn)
        for r in inv:
            origin = (r["meta"] or {}).get("origin_asset_uid")
            if origin:  # món mang từ Ngoại Giới vào: trả lại kho nếu còn, đánh dấu mất nếu hỏng
                st = "owned" if r["status"] == "owned" and r["quantity"] > 0 else "lost"
                await self.db.execute("UPDATE player_artifacts SET status=$2, locked_lifetime_id=NULL WHERE asset_uid=$1", origin, st, conn=conn)
                s.returned += st == "owned"
                if st == "lost":
                    s.lines.append(f"«{r['name']}» đã thất lạc trong nhân sinh này.")
                continue
            if not eligible or r["source"] == "origin":
                continue
            if r["status"] in ("destroyed", "lost", "sold"):
                await put(r["item_uid"], "item", r["item_id"], r["name"], r["grade"], top_item, r["category"], {}, r["quantity"], "destroyed", 0)
                s.destroyed += 1
                continue
            ok, keep = roll(r["item_uid"], r["grade"], top_item)
            await put(r["item_uid"], "item", r["item_id"], r["name"], r["grade"], top_item, r["category"], r["meta"] or {}, r["quantity"],
                      "available" if ok else "unrecoverable", keep)
            s.available += ok
            s.unrecoverable += not ok

        # ── công pháp, kỹ năng, tri thức
        for r in await self.db.fetch("SELECT * FROM character_skills WHERE character_id=$1", character_id, conn=conn):
            if (r["payload"] or {}).get("origin_asset_uid") or not eligible:
                continue
            ok, keep = roll(r["skill_uid"], r["grade"], top_tech)
            await put(r["skill_uid"], r["kind"], r["skill_key"], r["name"], r["grade"], top_tech, None,
                      {"layers": r["layers"], "level": r["level"], "grade_name": r["grade_name"], **(r["payload"] or {})}, 1,
                      "available" if ok else "unrecoverable", keep)
            s.available += ok
            s.unrecoverable += not ok

        # ── thể chất / huyết mạch (chỉ loại 'physique'/'bloodline' sinh ra hoặc thức tỉnh trong đời)
        for r in await self.db.fetch("SELECT * FROM character_traits WHERE character_id=$1 AND kind IN ('physique','bloodline')", character_id, conn=conn):
            if (r["data"] or {}).get("origin_asset_uid") or not eligible:
                continue
            ok, keep = roll(f"trait{r['trait_id']}", 5, top_tech)
            await put(f"trait{r['trait_id']}", r["kind"], f"{world_key}:{r['trait_key']}", r["name"], 3, top_tech, None, r["data"] or {}, 1,
                      "available" if ok else "unrecoverable", keep)
            s.available += ok
            s.unrecoverable += not ok
        return s
