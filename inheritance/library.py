"""Kho Ngoại Giới: 5 bảng cùng cấu trúc; ánh xạ loại tài sản → bảng."""
from __future__ import annotations

from typing import Any

from database.db import Database
from worlds.shared.compatibility import AssetDescriptor
from worlds.shared.world_registry import WorldRegistry

KIND_TABLE = {"cong_phap": "player_cultivation_library", "than_thong": "player_techniques", "ky_nang": "player_skills",
              "tri_thuc": "player_skills", "item": "player_artifacts", "physique": "player_physiques", "bloodline": "player_physiques"}
TABLES = ("player_cultivation_library", "player_techniques", "player_skills", "player_artifacts", "player_physiques")
COMPAT_KIND = {"cong_phap": "technique", "than_thong": "technique", "ky_nang": "skill", "tri_thuc": "knowledge",
               "item": "item", "physique": "physique", "bloodline": "bloodline"}
TABLE_LABEL = {"player_cultivation_library": "Tàng Kinh Các – Công pháp", "player_techniques": "Thần Thông Điện",
               "player_skills": "Kỹ năng & Tri thức", "player_artifacts": "Vạn Bảo Các", "player_physiques": "Thể Chất Điện"}


class LibraryService:
    def __init__(self, db: Database, registry: WorldRegistry):
        self.db, self.registry = db, registry

    async def list(self, user_id: int, table: str, *, status: str | None = "owned", limit: int = 25, offset: int = 0) -> list[dict]:
        assert table in TABLES
        rows = await self.db.fetch(
            f"SELECT * FROM {table} WHERE user_id=$1 AND ($2::text IS NULL OR status=$2) ORDER BY grade DESC, acquired_at DESC LIMIT $3 OFFSET $4",
            user_id, status, limit, offset)
        return [dict(r) for r in rows]

    async def count(self, user_id: int, table: str, status: str | None = "owned") -> int:
        return await self.db.fetchval(f"SELECT count(*) FROM {table} WHERE user_id=$1 AND ($2::text IS NULL OR status=$2)", user_id, status)

    async def get(self, user_id: int, table: str, asset_uid: str, conn=None) -> dict | None:
        assert table in TABLES
        r = await self.db.fetchrow(f"SELECT * FROM {table} WHERE asset_uid=$1 AND user_id=$2", asset_uid, user_id, conn=conn)
        return dict(r) if r else None

    async def find_by_name(self, user_id: int, table: str, name: str) -> dict | None:
        r = await self.db.fetchrow(f"SELECT * FROM {table} WHERE user_id=$1 AND status IN ('owned','carried') AND name ILIKE $2 ORDER BY grade DESC LIMIT 1",
                                   user_id, f"%{name}%")
        return dict(r) if r else None

    async def insert(self, conn, user_id: int, table: str, a: dict[str, Any]) -> str:
        assert table in TABLES
        row = await conn.fetchrow(
            f"""INSERT INTO {table}(user_id, asset_key, name, name_original, world_key, family, kind, category, grade, max_grade, grade_name,
                                    quantity, payload, cross_world, source_lifetime_id)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15) RETURNING asset_uid""",
            user_id, a["asset_key"], a["name"], a.get("name_original"), a["world_key"], a["family"], a["kind"], a.get("category"),
            a.get("grade", 0), a.get("max_grade", 1), a.get("grade_name"), a.get("quantity", 1), a.get("payload", {}),
            a.get("cross_world", True), a.get("source_lifetime_id"))
        return str(row["asset_uid"])

    def descriptor(self, row: dict) -> AssetDescriptor:
        return AssetDescriptor(kind=COMPAT_KIND.get(row.get("kind", "technique"), "technique"), key=row["asset_key"], name=row["name"],
                               world_key=row["world_key"], family=row["family"], grade=row.get("grade", 0), max_grade=max(1, row.get("max_grade", 1)),
                               cross_world=row.get("cross_world", True), is_currency=bool((row.get("payload") or {}).get("is_currency")),
                               min_target_rank=(row.get("payload") or {}).get("min_rank", 0))
