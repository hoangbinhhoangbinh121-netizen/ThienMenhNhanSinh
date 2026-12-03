from __future__ import annotations

import json
import time

import aiohttp

from ai.base import AIRequest, AIResponse, Provider, ProviderError

# Các model Gemini có "suy nghĩ" (2.5 trở lên) tính token suy nghĩ CHUNG với câu trả lời trong maxOutputTokens.
# Cap nhỏ (vd 900, hoặc 20 của health-check) bị phần suy nghĩ ăn hết → trả về rỗng. Nên nâng sàn cho các dòng này.
THINKING_MIN_OUTPUT = 16384
_NO_THINKING_PREFIXES = ("gemini-1", "gemini-2.0")


def _err_text(raw: str) -> str:
    """Rút gọn phản hồi lỗi của Google: lấy trường error.message nếu là JSON, gộp khoảng trắng."""
    try:
        msg = json.loads(raw)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        msg = raw
    return " ".join(str(msg).split())[:300]


def split_models(model: str) -> list[str]:
    return [m.strip() for m in (model or "").split(",") if m.strip()]


class GeminiProvider(Provider):
    def __init__(self, name: str = "gemini", base_url: str = "https://generativelanguage.googleapis.com/v1beta", thinking_level: str = ""):
        self.name, self.base_url = name, base_url.rstrip("/")
        self.thinking_level = (thinking_level or "").strip().lower()
        self._thinking_ok = True  # tự tắt nếu API từ chối trường thinking (tránh làm hỏng mọi yêu cầu)
        self._dead: set[str] = set()  # model bị 404 (không tồn tại/đã ngừng) → lần sau bỏ qua

    def _body(self, req: AIRequest, model: str, with_thinking: bool) -> dict:
        max_out = req.max_tokens
        if not model.startswith(_NO_THINKING_PREFIXES):
            max_out = max(max_out, THINKING_MIN_OUTPUT)
        gen: dict = {"temperature": req.temperature, "maxOutputTokens": max_out}
        if req.json_mode:
            gen["responseMimeType"] = "application/json"
        if with_thinking and self.thinking_level:
            gen["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        return {"systemInstruction": {"parts": [{"text": req.system}]},
                "contents": [{"role": "user", "parts": [{"text": req.user}]}], "generationConfig": gen}

    async def _call(self, req: AIRequest, model: str, api_key: str, timeout: float) -> dict:
        for attempt in (0, 1):
            use_thinking = self._thinking_ok and bool(self.thinking_level)
            body = self._body(req, model, use_thinking)
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
                    # key đặt ở header (không để trên URL để khỏi lọt vào log)
                    async with s.post(f"{self.base_url}/models/{model}:generateContent", json=body, headers={"x-goog-api-key": api_key}) as r:
                        if r.status >= 400:
                            text = _err_text((await r.text())[:2000])
                            if r.status == 400 and use_thinking and attempt == 0 and "think" in text.lower():
                                self._thinking_ok = False  # API không nhận thinkingConfig → thử lại 1 lần không có nó
                                continue
                            bad_key = r.status in (401, 403) or (r.status == 400 and "api key" in text.lower())  # Google trả 400 khi key sai
                            raise ProviderError(f"gemini {model} HTTP {r.status}: {text}", status=r.status,
                                                retryable=r.status in (408, 429) or r.status >= 500, auth=bad_key)
                        return await r.json()
            except (aiohttp.ClientError, TimeoutError) as e:
                raise ProviderError(f"gemini lỗi mạng: {type(e).__name__}", retryable=True) from e
        raise ProviderError("gemini: yêu cầu thất bại", retryable=False)  # không tới được; để type-checker yên tâm

    async def complete(self, req: AIRequest, *, api_key: str, model: str, timeout: float) -> AIResponse:
        t0 = time.monotonic()
        models = split_models(model)
        if not models:
            raise ProviderError("gemini: chưa đặt GEMINI_MODEL", retryable=False)
        candidates = [m for m in models if m not in self._dead] or models  # hết model sống thì thử lại tất cả
        data, used, last_err = None, candidates[0], None
        for i, m in enumerate(candidates):
            try:
                data, used = await self._call(req, m, api_key, timeout), m
                break
            except ProviderError as e:
                if e.status == 404 and i < len(candidates) - 1:  # model không tồn tại → thử model dự phòng kế tiếp
                    self._dead.add(m)
                    last_err = e
                    continue
                if e.status in (500, 502, 503, 504) and i < len(candidates) - 1:  # model đang quá tải (503 high demand) → thử ngay model dự phòng, không đánh dấu chết
                    last_err = e
                    continue
                if e.status == 404:
                    self._dead.add(m)
                raise
        if data is None:  # không xảy ra, nhưng đừng để lỗi khó hiểu
            raise last_err or ProviderError("gemini: không có phản hồi", retryable=False)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError("gemini bị chặn hoặc trả về rỗng", retryable=False) from e
        u = data.get("usageMetadata") or {}
        # token suy nghĩ được tính phí như token đầu ra
        out_tokens = (u.get("candidatesTokenCount", 0) or 0) + (u.get("thoughtsTokenCount", 0) or 0)
        return AIResponse(text, self.name, used, u.get("promptTokenCount", 0), out_tokens, int((time.monotonic() - t0) * 1000))
