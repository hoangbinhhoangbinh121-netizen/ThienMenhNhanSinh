from __future__ import annotations

import time

import aiohttp

from ai.base import AIRequest, AIResponse, Provider, ProviderError


class GeminiProvider(Provider):
    def __init__(self, name: str = "gemini", base_url: str = "https://generativelanguage.googleapis.com/v1beta"):
        self.name, self.base_url = name, base_url.rstrip("/")

    async def complete(self, req: AIRequest, *, api_key: str, model: str, timeout: float) -> AIResponse:
        gen = {"temperature": req.temperature, "maxOutputTokens": req.max_tokens}
        if req.json_mode:
            gen["responseMimeType"] = "application/json"
        body = {"systemInstruction": {"parts": [{"text": req.system}]},
                "contents": [{"role": "user", "parts": [{"text": req.user}]}], "generationConfig": gen}
        t0 = time.monotonic()
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
                # key đặt ở header (không để trên URL để khỏi lọt vào log)
                async with s.post(f"{self.base_url}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": api_key}) as r:
                    if r.status >= 400:
                        text = (await r.text())[:300]
                        raise ProviderError(f"gemini HTTP {r.status}: {text}", status=r.status,
                                            retryable=r.status in (408, 429) or r.status >= 500, auth=r.status in (401, 403))
                    data = await r.json()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise ProviderError(f"gemini lỗi mạng: {type(e).__name__}", retryable=True) from e
        try:
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError("gemini bị chặn hoặc trả về rỗng", retryable=False) from e
        u = data.get("usageMetadata") or {}
        return AIResponse(text, self.name, model, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0), int((time.monotonic() - t0) * 1000))
