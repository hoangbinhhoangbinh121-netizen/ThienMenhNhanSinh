from __future__ import annotations

from database.cache import MemoryCache


class RateLimiter:
    """Giới hạn số lần gọi theo cửa sổ cố định (Redis hoặc bộ nhớ)."""

    def __init__(self, cache):
        self.cache = cache

    async def hit(self, bucket: str, user_id: int, limit: int, window: int) -> bool:
        n = await self.cache.incr(f"rl:{bucket}:{user_id}", window)
        return n <= limit
