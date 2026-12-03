"""API Manager: nhiều key, nhiều provider, fallback, retry, rate limit, circuit breaker, theo dõi token/chi phí."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import time
import uuid
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ai.base import AIRequest, AIResponse, AIUnavailable, Provider, ProviderError
from ai.jsonutil import extract_json

log = logging.getLogger(__name__)
UsageSink = Callable[[dict], Awaitable[None]]


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:8]


@dataclass
class KeyState:
    key: str
    fp: str = ""
    cooldown_until: float = 0.0
    disabled: bool = False
    failures: int = 0
    last_used: float = 0.0

    def __post_init__(self) -> None:
        self.fp = fingerprint(self.key)

    def __repr__(self) -> str:  # không bao giờ in key ra log
        return f"KeyState({self.fp})"


class KeyPool:
    def __init__(self, keys: list[str]):
        self.keys = [KeyState(k) for k in keys]
        self._i = 0

    def acquire(self, now: float | None = None) -> KeyState | None:
        now = time.monotonic() if now is None else now
        for _ in range(len(self.keys)):
            ks = self.keys[self._i % len(self.keys)]
            self._i += 1
            if not ks.disabled and ks.cooldown_until <= now:
                ks.last_used = now
                return ks
        return None

    @property
    def healthy(self) -> int:
        now = time.monotonic()
        return sum(1 for k in self.keys if not k.disabled and k.cooldown_until <= now)


class CircuitBreaker:
    def __init__(self, threshold: int = 5, reset_after: float = 60.0):
        self.threshold, self.reset_after = threshold, reset_after
        self.failures, self.opened_at = 0, 0.0

    @property
    def state(self) -> str:
        if self.failures < self.threshold:
            return "closed"
        return "half_open" if time.monotonic() - self.opened_at >= self.reset_after else "open"

    def allow(self) -> bool:
        return self.state != "open"

    def success(self) -> None:
        self.failures, self.opened_at = 0, 0.0

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


class TokenBucket:
    def __init__(self, rpm: int):
        self.capacity = max(1, rpm)
        self.tokens = float(self.capacity)
        self.rate = self.capacity / 60.0
        self.t = time.monotonic()

    def take(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


@dataclass
class ProviderRuntime:
    name: str
    provider: Provider
    model: str
    keys: KeyPool
    breaker: CircuitBreaker = field(default_factory=CircuitBreaker)
    bucket: TokenBucket = field(default_factory=lambda: TokenBucket(60))
    price_in: float = 0.0
    price_out: float = 0.0
    max_retries: int = 2
    timeout: float = 60.0
    enabled: bool = True
    is_mock: bool = False
    stats: dict = field(default_factory=lambda: {"calls": 0, "errors": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "last_error": ""})


class APIManager:
    def __init__(self, runtimes: list[ProviderRuntime], *, role_provider: dict[str, str] | None = None,
                 usage_sink: UsageSink | None = None, sleep=asyncio.sleep):
        if not runtimes:
            raise ValueError("Cần ít nhất một provider AI")
        self.runtimes = runtimes
        self.role_provider = role_provider or {}
        self.usage_sink = usage_sink
        self._sleep = sleep

    # ---- điều phối
    def _order(self, req: AIRequest) -> list[ProviderRuntime]:
        order = [r for r in self.runtimes if r.enabled]
        pref = self.role_provider.get(req.role.value)
        if pref:
            order.sort(key=lambda r: r.name != pref)  # sort ổn định: provider ưu tiên lên đầu
        order.sort(key=lambda r: r.is_mock)  # mock luôn là lựa chọn cuối cùng
        return order

    async def complete(self, req: AIRequest) -> AIResponse:
        rid = uuid.uuid4().hex[:12]
        errors: list[str] = []
        order = self._order(req)
        for idx, rt in enumerate(order):
            if not rt.breaker.allow():
                errors.append(f"{rt.name}: circuit open")
                continue
            if not rt.bucket.take():
                errors.append(f"{rt.name}: rate limit nội bộ")
                continue
            resp = await self._try_provider(rt, req, errors)
            if resp is not None:
                return resp
            nxt = next((r.name for r in order[idx + 1:] if r.enabled), None)
            await self._log("fallback", {"request_id": rid, "from": rt.name, "to": nxt, "reason": errors[-1] if errors else ""})
        await self._log("request_failed", {"request_id": rid, "role": req.role.value, "errors": errors})
        log.error("Mọi provider AI đều lỗi (%s): %s", req.role.value, " | ".join(errors[-4:])[:600])
        raise AIUnavailable("Mọi nhà cung cấp AI đều không phản hồi: " + " | ".join(errors[-4:]))

    async def _try_provider(self, rt: ProviderRuntime, req: AIRequest, errors: list[str]) -> AIResponse | None:
        for attempt in range(rt.max_retries + 1):
            ks = rt.keys.acquire()
            if ks is None:
                errors.append(f"{rt.name}: hết key khả dụng")
                return None
            try:
                resp = await rt.provider.complete(req, api_key=ks.key, model=rt.model, timeout=rt.timeout)
            except ProviderError as e:
                rt.stats["errors"] += 1
                rt.stats["last_error"] = str(e)[:300]
                log.warning("AI %s[%s] lỗi (lần %d/%d): %s", rt.name, ks.fp, attempt + 1, rt.max_retries + 1, str(e)[:300])
                ks.failures += 1
                errors.append(f"{rt.name}[{ks.fp}]: {e}")
                await self._log("usage", {"provider": rt.name, "model": rt.model, "role": req.role.value, "ok": False})
                if e.auth:
                    ks.disabled = True
                    log.error("Key %s của %s bị từ chối (401/403) – vô hiệu hoá", ks.fp, rt.name)
                    continue
                if e.status == 429:
                    ks.cooldown_until = time.monotonic() + (e.retry_after or 30.0)
                    continue
                if not e.retryable:
                    rt.breaker.failure()
                    return None
                await self._sleep(min(8.0, 0.5 * 2 ** attempt) + random.random() * 0.25)
                continue
            rt.breaker.success()
            ks.failures = 0
            cost = (resp.prompt_tokens * rt.price_in + resp.completion_tokens * rt.price_out) / 1_000_000
            s = rt.stats
            s["calls"] += 1
            s["prompt_tokens"] += resp.prompt_tokens
            s["completion_tokens"] += resp.completion_tokens
            s["cost_usd"] += cost
            await self._log("usage", {"provider": rt.name, "model": rt.model, "role": req.role.value, "ok": True,
                                      "prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
                                      "cost_usd": cost, "latency_ms": resp.latency_ms})
            return resp
        rt.breaker.failure()
        return None

    async def complete_json(self, req: AIRequest) -> tuple[dict, AIResponse]:
        """Gọi AI và ép trả JSON; nếu hỏng cú pháp thì yêu cầu sửa 1 lần."""
        resp = await self.complete(req)
        try:
            return extract_json(resp.text), resp
        except ValueError:
            fix = AIRequest(req.role, req.system, req.user + "\n\nLƯU Ý: lần trước bạn trả về JSON sai cú pháp. CHỈ trả về MỘT object JSON hợp lệ, không giải thích.",
                            True, req.max_tokens, max(0.2, req.temperature - 0.4), req.meta)
            resp2 = await self.complete(fix)
            return extract_json(resp2.text), resp2

    # ---- quản trị
    async def health_check(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        ping = AIRequest(_ping_role(), "Trả về JSON {\"ok\": true}", "ping", True, 20, 0.0, {"kind": "ping"})
        for rt in self.runtimes:
            t0 = time.monotonic()
            try:
                ks = rt.keys.acquire()
                if ks is None:
                    raise ProviderError("hết key khả dụng", retryable=False)
                await rt.provider.complete(ping, api_key=ks.key, model=rt.model, timeout=min(rt.timeout, 20))
                out[rt.name] = {"ok": True, "latency_ms": int((time.monotonic() - t0) * 1000)}
            except ProviderError as e:
                out[rt.name] = {"ok": False, "error": str(e)[:300]}
        return out

    def status(self) -> list[dict]:
        return [{"name": r.name, "model": r.model, "enabled": r.enabled, "mock": r.is_mock, "breaker": r.breaker.state,
                 "keys_healthy": r.keys.healthy, "keys_total": len(r.keys.keys), **r.stats} for r in self.runtimes]

    def set_enabled(self, name: str, enabled: bool) -> bool:
        for r in self.runtimes:
            if r.name == name:
                r.enabled = enabled
                return True
        return False

    def set_primary(self, name: str) -> bool:
        for i, r in enumerate(self.runtimes):
            if r.name == name:
                self.runtimes.insert(0, self.runtimes.pop(i))
                return True
        return False

    async def _log(self, kind: str, payload: dict) -> None:
        if self.usage_sink:
            try:
                await self.usage_sink({"kind": kind, **payload})
            except Exception:  # log lỗi không được làm hỏng luồng chính
                log.exception("usage_sink lỗi")


def _ping_role():
    from ai.base import Role
    return Role.MEMORY_KEEPER


def build_manager(settings, usage_sink: UsageSink | None = None) -> APIManager:
    from ai.providers.gemini import GeminiProvider
    from ai.providers.mock import MockProvider
    from ai.providers.openai_compat import OpenAICompatProvider

    rts: list[ProviderRuntime] = []
    for pc in settings.providers:
        prov: Provider = GeminiProvider(pc.name, pc.base_url, thinking_level=pc.thinking_level) if pc.kind == "gemini" else OpenAICompatProvider(pc.name, pc.base_url)
        rts.append(ProviderRuntime(pc.name, prov, pc.model, KeyPool(list(pc.api_keys)), bucket=TokenBucket(pc.rpm),
                                   price_in=pc.price_in, price_out=pc.price_out, max_retries=pc.max_retries, timeout=pc.timeout))
    if settings.allow_mock_ai or not rts:
        rts.append(ProviderRuntime("mock", MockProvider(), "mock-v1", KeyPool(["mock"]), bucket=TokenBucket(10_000), is_mock=True))
    return APIManager(rts, role_provider=settings.role_provider, usage_sink=usage_sink)
