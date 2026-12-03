"""OpenAI & mọi API tương thích (DeepSeek, OpenRouter, vLLM, ...)."""
from __future__ import annotations

import time

import aiohttp

from ai.base import AIRequest, AIResponse, Provider, ProviderError


class OpenAICompatProvider(Provider):
    def __init__(self, name: str, base_url: str):
        self.name, self.base_url = name, base_url.rstrip("/")

    async def complete(self, req: AIRequest, *, api_key: str, model: str, timeout: float) -> AIResponse:
        body = {"model": model, "temperature": req.temperature, "max_tokens": req.max_tokens,
                "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}]}
        if req.json_mode:
            body["response_format"] = {"type": "json_object"}
        t0 = time.monotonic()
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
                async with s.post(f"{self.base_url}/chat/completions", json=body, headers={"Authorization": f"Bearer {api_key}"}) as r:
                    if r.status >= 400:
                        text = (await r.text())[:300]
                        ra = r.headers.get("Retry-After")
                        raise ProviderError(f"{self.name} HTTP {r.status}: {text}", status=r.status,
                                            retryable=r.status in (408, 409, 429) or r.status >= 500,
                                            retry_after=float(ra) if ra and ra.replace(".", "").isdigit() else None,
                                            auth=r.status in (401, 403))
                    data = await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise ProviderError(f"{self.name} lỗi mạng: {type(e).__name__}", retryable=True) from e
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"{self.name} trả về định dạng lạ", retryable=False) from e
        u = data.get("usage") or {}
        return AIResponse(text, self.name, model, u.get("prompt_tokens", 0), u.get("completion_tokens", 0), int((time.monotonic() - t0) * 1000))
