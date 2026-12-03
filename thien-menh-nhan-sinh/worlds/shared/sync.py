"""Đồng bộ World Registry → PostgreSQL (versioned)."""
from __future__ import annotations

import dataclasses
import logging

from database.db import Database
from worlds.shared.world_registry import WorldRegistry

log = logging.getLogger(__name__)


async def sync_registry(db: Database, registry: WorldRegistry) -> None:
    async with db.transaction() as conn:
        for w in registry.all():
            p = w.profile
            await conn.execute(
                """INSERT INTO worlds(world_id, world_key, name, han_name, current_version) VALUES($1,$2,$3,$4,$5)
                   ON CONFLICT (world_id) DO UPDATE SET name=EXCLUDED.name, han_name=EXCLUDED.han_name, current_version=EXCLUDED.current_version""",
                p.world_id, p.key, p.name, p.han_name, p.version)
            fp = p.fingerprint()
            old = await conn.fetchrow("SELECT fingerprint FROM world_versions WHERE world_id=$1 AND version=$2", p.world_id, p.version)
            if old and old["fingerprint"] != fp:
                log.warning("World %s v%s đã đổi nội dung nhưng chưa tăng version – cập nhật bản ghi.", p.key, p.version)
            await conn.execute(
                """INSERT INTO world_versions(world_id, version, fingerprint) VALUES($1,$2,$3)
                   ON CONFLICT (world_id, version) DO UPDATE SET fingerprint=EXCLUDED.fingerprint""", p.world_id, p.version, fp)
            wid, ver = p.world_id, p.version
            await conn.execute("INSERT INTO world_profiles VALUES($1,$2,$3) ON CONFLICT (world_id, version) DO UPDATE SET profile=EXCLUDED.profile",
                               wid, ver, dataclasses.asdict(p))
            await conn.execute("DELETE FROM world_rules WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_rules VALUES($1,$2,$3,$4)", [(wid, ver, k, v) for k, v in p.rules.items()])
            await conn.execute("DELETE FROM world_regions WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_regions VALUES($1,$2,$3,$4)", [(wid, ver, r, r) for r in p.regions])
            await conn.execute("INSERT INTO world_economies VALUES($1,$2,$3,$4) ON CONFLICT (world_id, version) DO UPDATE SET base_currency=EXCLUDED.base_currency, config=EXCLUDED.config",
                               wid, ver, p.base_currency.key, {"item_grades": list(p.item_grades), "resources": list(p.resources)})
            await conn.execute("DELETE FROM world_currencies WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_currencies VALUES($1,$2,$3,$4,$5,$6)", [(wid, ver, c.key, c.name, c.value, c.kind) for c in p.currencies])
            await conn.execute("DELETE FROM world_item_definitions WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_item_definitions VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9)",
                                   [(wid, ver, i.key, p.item_id(i.key), i.name, i.category, i.grade, i.value, i.description) for i in p.items])
            if p.power_system:
                await conn.execute("INSERT INTO world_power_systems VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT (world_id, version) DO UPDATE SET realms=EXCLUDED.realms",
                                   wid, ver, p.power_system.key, p.power_system.name, p.power_family, [dataclasses.asdict(r) for r in p.power_system.realms])
            await conn.execute("DELETE FROM world_professions WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_professions VALUES($1,$2,$3,$4)", [(wid, ver, x.key, x.name) for x in p.professions])
            await conn.execute("DELETE FROM world_factions WHERE world_id=$1 AND version=$2", wid, ver)
            await conn.executemany("INSERT INTO world_factions VALUES($1,$2,$3,$4,$5)", [(wid, ver, t.key, t.name, t.rank) for t in p.faction_tiers])
    log.info("Đã đồng bộ %d thế giới vào DB", len(registry.all()))
