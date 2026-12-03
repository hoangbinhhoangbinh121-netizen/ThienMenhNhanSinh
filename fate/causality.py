"""Causality Engine: mỗi hành động quan trọng ghi nguyên nhân → hậu quả có hạn trả."""
from __future__ import annotations

from database.db import Database


class CausalityEngine:
    def __init__(self, db: Database):
        self.db = db

    async def record(self, conn, *, lifetime_id, turn: int, game_seconds: int, delay_seconds: int, cause: str,
                     consequence: str, subject: str = "", target: str = "") -> None:
        await self.db.execute(
            """INSERT INTO causality_records(lifetime_id, turn, game_seconds, due_seconds, cause, subject, target, consequence)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8)""",
            lifetime_id, turn, game_seconds, game_seconds + delay_seconds, cause[:300], subject[:100], target[:100], consequence[:400], conn=conn)

    async def due(self, lifetime_id, now_seconds: int, conn=None) -> list[dict]:
        rows = await self.db.fetch(
            "SELECT * FROM causality_records WHERE lifetime_id=$1 AND status='pending' AND due_seconds <= $2 ORDER BY due_seconds LIMIT 5",
            lifetime_id, now_seconds, conn=conn)
        return [dict(r) for r in rows]

    async def mark_manifested(self, conn, ids: list[int], event_id: int | None = None) -> None:
        if ids:
            await self.db.execute("UPDATE causality_records SET status='manifested', linked_event_id=$2 WHERE cause_id = ANY($1::bigint[])", ids, event_id, conn=conn)

    async def pending_count(self, lifetime_id) -> int:
        return await self.db.fetchval("SELECT count(*) FROM causality_records WHERE lifetime_id=$1 AND status='pending'", lifetime_id)
