"""Lớp truy cập cơ sở dữ liệu: PostgreSQL (asyncpg) hoặc SQLite (một file .db) – chọn bằng DATABASE_URL.

  DATABASE_URL=sqlite:///data/tmns.db        → SQLite (mặc định, không cần máy chủ DB)
  DATABASE_URL=postgresql://user:pass@host/db → PostgreSQL
"""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

try:  # asyncpg chỉ cần khi dùng PostgreSQL
    import asyncpg
except ImportError:  # pragma: no cover
    asyncpg = None  # type: ignore[assignment]

from database.sqlite_db import SqliteDatabase, UniqueViolationError as _SqliteUnique, sqlite_path_from_url

log = logging.getLogger(__name__)
SCHEMA = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 1


async def _init_conn(conn: "asyncpg.Connection") -> None:
    await conn.set_type_codec("jsonb", encoder=lambda v: json.dumps(v, ensure_ascii=False), decoder=json.loads, schema="pg_catalog")
    await conn.set_type_codec("json", encoder=lambda v: json.dumps(v, ensure_ascii=False), decoder=json.loads, schema="pg_catalog")


class Database:
    def __init__(self, dsn: str, min_size: int = 2, max_size: int = 10) -> None:
        self.dsn, self.min_size, self.max_size = dsn, min_size, max_size
        self.pool: "asyncpg.Pool | None" = None
        if asyncpg is None:
            raise RuntimeError("Thiếu thư viện asyncpg cho PostgreSQL. Dùng SQLite: DATABASE_URL=sqlite:///data/tmns.db")

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(self.dsn, min_size=self.min_size, max_size=self.max_size, init=_init_conn, command_timeout=30)

    async def close(self) -> None:
        if self.pool:
            await self.pool.close()

    async def apply_schema(self) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
            done = await conn.fetchval("SELECT max(version) FROM schema_migrations") or 0
            if done < SCHEMA_VERSION:
                log.info("Áp dụng schema v%s", SCHEMA_VERSION)
                async with conn.transaction():
                    await conn.execute(SCHEMA.read_text(encoding="utf-8"))
                    await conn.execute("INSERT INTO schema_migrations(version) VALUES($1) ON CONFLICT DO NOTHING", SCHEMA_VERSION)

    def _ex(self, conn: asyncpg.Connection | None):
        return conn or self.pool

    async def fetch(self, sql: str, *args: Any, conn=None) -> list[asyncpg.Record]:
        return await self._ex(conn).fetch(sql, *args)

    async def fetchrow(self, sql: str, *args: Any, conn=None) -> "asyncpg.Record | None":
        return await self._ex(conn).fetchrow(sql, *args)

    async def fetchval(self, sql: str, *args: Any, conn=None) -> Any:
        return await self._ex(conn).fetchval(sql, *args)

    async def execute(self, sql: str, *args: Any, conn=None) -> str:
        return await self._ex(conn).execute(sql, *args)

    async def executemany(self, sql: str, rows: list[tuple], conn=None) -> None:
        if rows:
            await self._ex(conn).executemany(sql, rows)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator["asyncpg.Connection"]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                yield conn


# Lỗi "vi phạm UNIQUE" của cả hai backend – dùng để bắt lỗi trùng khoá mà không phụ thuộc loại DB.
UNIQUE_VIOLATIONS: tuple[type[BaseException], ...] = (_SqliteUnique,) + ((asyncpg.UniqueViolationError,) if asyncpg else ())


def open_database(url: str):
    """Tạo đối tượng DB phù hợp với DATABASE_URL (chưa kết nối)."""
    path = sqlite_path_from_url(url)
    if path is not None:
        return SqliteDatabase(path)
    if asyncpg is None:
        # v3: host nhỏ (VibeHost…) không có PostgreSQL/asyncpg → không sập nữa, tự dùng file SQLite mặc định.
        log.warning("DATABASE_URL không phải SQLite nhưng chưa cài asyncpg → TỰ DÙNG SQLite (data/tmns.db). "
                    "Muốn dùng PostgreSQL: cài requirements-postgres.txt. Muốn tắt cảnh báo này: đặt DATABASE_URL=sqlite:///data/tmns.db")
        return SqliteDatabase("data/tmns.db")
    return Database(url)
