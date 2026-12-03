"""Di Sản Điện: thu hồi tài sản về Ngoại Giới – nguyên tử, đúng một lần."""
from __future__ import annotations

from database.db import Database
from inheritance.library import KIND_TABLE, LibraryService
from worlds.shared.world_registry import WorldRegistry


class ClaimError(Exception):
    pass


class DiSanService:
    def __init__(self, db: Database, lib: LibraryService, registry: WorldRegistry):
        self.db, self.lib, self.registry = db, lib, registry

    async def available(self, user_id: int, lifetime_id: str | None = None, limit: int = 25) -> list[dict]:
        rows = await self.db.fetch(
            """SELECT * FROM legacy_records WHERE user_id=$1 AND status='available' AND ($2::uuid IS NULL OR lifetime_id=$2)
               ORDER BY grade DESC, created_at LIMIT $3""", user_id, lifetime_id, limit)
        return [dict(r) for r in rows]

    async def pending_lifetimes(self, user_id: int) -> list[dict]:
        rows = await self.db.fetch(
            """SELECT l.lifetime_id, l.ending_type, l.ended_at, w.name AS world_name,
                      (SELECT count(*) FROM legacy_records r WHERE r.lifetime_id=l.lifetime_id AND r.status='available') AS n
               FROM lifetimes l JOIN worlds w USING(world_id)
               WHERE l.user_id=$1 AND l.status='ended' AND l.extraction_status='pending' ORDER BY l.ended_at DESC LIMIT 10""", user_id)
        return [dict(r) for r in rows]

    async def claim(self, user_id: int, record_id: str, conn=None) -> dict:
        if conn is None:
            async with self.db.transaction() as c:
                return await self.claim(user_id, record_id, conn=c)
        # UPDATE có điều kiện status='available' ⇒ hai lần bấm đồng thời chỉ một lần thắng
        rec = await conn.fetchrow(
            "UPDATE legacy_records SET status='claimed', claimed_at=now() WHERE record_id=$1 AND user_id=$2 AND status='available' RETURNING *",
            record_id, user_id)
        if rec is None:
            raise ClaimError("Tài sản này không còn khả dụng (đã thu hồi hoặc không thể thu hồi).")
        table = KIND_TABLE[rec["asset_kind"]]
        uid = await self.lib.insert(conn, user_id, table, {
            "asset_key": rec["asset_key"], "name": rec["name"], "world_key": rec["world_key"], "family": rec["family"], "kind": rec["asset_kind"],
            "category": rec["category"], "grade": rec["grade"], "max_grade": rec["max_grade"], "quantity": rec["quantity"],
            "grade_name": (rec["payload"] or {}).get("grade_name"), "payload": rec["payload"] or {}, "cross_world": rec["cross_world"],
            "source_lifetime_id": str(rec["lifetime_id"])})
        await conn.execute("INSERT INTO legacy_claims(record_id, user_id, target_table, asset_uid) VALUES($1,$2,$3,$4)", record_id, user_id, table, uid)
        left = await conn.fetchval("SELECT count(*) FROM legacy_records WHERE lifetime_id=$1 AND status='available'", rec["lifetime_id"])
        if left == 0:
            await conn.execute("UPDATE lifetimes SET extraction_status='done' WHERE lifetime_id=$1 AND extraction_status='pending'", rec["lifetime_id"])
        return {"asset_uid": uid, "table": table, "name": rec["name"], "kind": rec["asset_kind"]}

    async def claim_all(self, user_id: int, lifetime_id: str) -> list[dict]:
        out = []
        async with self.db.transaction() as conn:
            rows = await conn.fetch("SELECT record_id FROM legacy_records WHERE user_id=$1 AND lifetime_id=$2 AND status='available' ORDER BY grade DESC",
                                    user_id, lifetime_id)
            for r in rows:
                out.append(await self.claim(user_id, str(r["record_id"]), conn=conn))
        return out
