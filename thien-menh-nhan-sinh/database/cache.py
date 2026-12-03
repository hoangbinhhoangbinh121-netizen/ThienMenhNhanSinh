"""Cache + khoá phân tán: Redis nếu có, nếu không dùng bộ nhớ (1 tiến trình)."""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any


class LockBusy(Exception):
    pass


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def get_json(self, key: str) -> Any | None:
        item = self._data.get(key)
        if not item:
            return None
        exp, raw = item
        if exp and exp < time.monotonic():
            self._data.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl: int = 0) -> None:
        self._data[key] = (time.monotonic() + ttl if ttl else 0, json.dumps(value, ensure_ascii=False))

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def incr(self, key: str, ttl: int) -> int:
        exp, raw = self._data.get(key, (0, "0"))
        if exp and exp < time.monotonic():
            exp, raw = 0, "0"
        n = int(raw) + 1
        self._data[key] = (exp or time.monotonic() + ttl, str(n))
        return n

    @asynccontextmanager
    async def lock(self, name: str, ttl: int = 120, wait: float = 5.0):
        lk = self._locks.setdefault(name, asyncio.Lock())
        try:
            await asyncio.wait_for(lk.acquire(), wait)
        except asyncio.TimeoutError:
            raise LockBusy(name) from None
        try:
            yield
        finally:
            lk.release()

    async def close(self) -> None:
        pass


class RedisCache:
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis

        self.r = redis.from_url(url, decode_responses=True)

    async def get_json(self, key: str) -> Any | None:
        raw = await self.r.get(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any, ttl: int = 0) -> None:
        await self.r.set(key, json.dumps(value, ensure_ascii=False), ex=ttl or None)

    async def delete(self, key: str) -> None:
        await self.r.delete(key)

    async def incr(self, key: str, ttl: int) -> int:
        n = await self.r.incr(key)
        if n == 1:
            await self.r.expire(key, ttl)
        return int(n)

    @asynccontextmanager
    async def lock(self, name: str, ttl: int = 120, wait: float = 5.0):
        token, key, deadline = uuid.uuid4().hex, f"lock:{name}", time.monotonic() + wait
        while not await self.r.set(key, token, nx=True, ex=ttl):
            if time.monotonic() > deadline:
                raise LockBusy(name)
            await asyncio.sleep(0.05)
        try:
            yield
        finally:  # chỉ xoá nếu vẫn là chủ khoá
            await self.r.eval("if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end return 0", 1, key, token)

    async def ping(self) -> None:
        await self.r.ping()

    async def close(self) -> None:
        await self.r.aclose()


def make_cache(url: str | None):
    return RedisCache(url) if url else MemoryCache()


async def make_cache_checked(url: str | None):
    """v3: như make_cache nhưng nếu Redis không kết nối được (chưa cài/không chạy) thì quay về cache bộ nhớ thay vì để mọi lệnh lỗi."""
    if not url:
        return MemoryCache()
    import logging

    try:
        cache = RedisCache(url)
        await asyncio.wait_for(cache.ping(), 5)
        return cache
    except Exception as e:  # ImportError, ConnectionError, Timeout…
        logging.getLogger(__name__).warning("Không kết nối được Redis (%s) → dùng cache bộ nhớ. Bỏ trống REDIS_URL để tắt cảnh báo.", type(e).__name__)
        return MemoryCache()
