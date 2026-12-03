"""Memory Keeper – hệ thống ký ức DUY NHẤT (nhân vật + NPC dùng chung logic, khác bảng lưu)."""
from __future__ import annotations

import re

from database.db import Database

_TABLES = {"character": ("character_memory", "character_id"), "npc": ("npc_memory", "npc_id")}
COMPACT_THRESHOLD, COMPACT_BATCH = 60, 20


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


class MemoryKeeper:
    def __init__(self, db: Database):
        self.db = db

    async def remember(self, kind: str, owner_id: str, game_seconds: int, content: str, *, importance: int = 3,
                       tag: str = "event", conn=None) -> None:
        table, col = _TABLES[kind]
        content = content.strip()[:400]
        if not content:
            return
        await self.db.execute(
            f"INSERT INTO {table}({col}, game_seconds, kind, content, importance) VALUES($1,$2,$3,$4,$5)",
            owner_id, game_seconds, tag, content, max(1, min(10, importance)), conn=conn)

    async def recall(self, kind: str, owner_id: str, query: str = "", k: int = 6, conn=None) -> list[str]:
        """Chọn k ký ức: điểm = độ quan trọng + trùng từ khoá + độ mới."""
        table, col = _TABLES[kind]
        rows = await self.db.fetch(
            f"SELECT memory_id, content, importance FROM {table} WHERE {col}=$1 ORDER BY memory_id DESC LIMIT 80", owner_id, conn=conn)
        qw = _words(query)
        scored = []
        for i, r in enumerate(rows):
            score = r["importance"] + 2 * len(qw & _words(r["content"])) + max(0, 3 - i * 0.2)
            scored.append((score, r["memory_id"], r["content"]))
        scored.sort(reverse=True)
        top = sorted(scored[:k], key=lambda x: x[1])  # trả về theo thứ tự thời gian
        return [c for _, _, c in top]

    async def compact(self, kind: str, owner_id: str, conn=None) -> bool:
        """Gộp các ký ức cũ ít quan trọng thành một dòng tóm tắt để ngữ cảnh AI không phình to."""
        table, col = _TABLES[kind]
        n = await self.db.fetchval(f"SELECT count(*) FROM {table} WHERE {col}=$1", owner_id, conn=conn)
        if n <= COMPACT_THRESHOLD:
            return False
        rows = await self.db.fetch(
            f"SELECT memory_id, content, game_seconds FROM {table} WHERE {col}=$1 AND importance <= 4 ORDER BY memory_id LIMIT $2",
            owner_id, COMPACT_BATCH, conn=conn)
        if len(rows) < COMPACT_BATCH // 2:
            return False
        summary = "Tóm lược: " + " | ".join(r["content"][:70] for r in rows)
        await self.db.execute(f"DELETE FROM {table} WHERE memory_id = ANY($1::bigint[])", [r["memory_id"] for r in rows], conn=conn)
        await self.db.execute(
            f"INSERT INTO {table}({col}, game_seconds, kind, content, importance) VALUES($1,$2,'summary',$3,4)",
            owner_id, rows[-1]["game_seconds"], summary[:900], conn=conn)
        return True
