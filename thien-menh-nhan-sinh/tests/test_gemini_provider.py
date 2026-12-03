"""v3: Gemini – sàn token đầu ra, thinkingLevel tuỳ chọn, tự lùi khi API từ chối, model dự phòng khi 404."""
import asyncio
import sys
import types
import unittest

try:
    import aiohttp  # noqa: F401
except ImportError:  # môi trường test không có aiohttp → giả lập tối thiểu
    stub = types.ModuleType("aiohttp")

    class _ClientError(Exception):
        pass

    stub.ClientError = _ClientError
    stub.ClientTimeout = lambda total=None: None
    stub.ClientSession = None
    sys.modules["aiohttp"] = stub

from ai.base import AIRequest, ProviderError, Role
from ai.providers import gemini as gm


class _Resp:
    def __init__(self, status, payload):
        self.status, self._p = status, payload

    async def text(self):
        return str(self._p)

    async def json(self):
        return self._p

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    calls: list = []
    script: list = []

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def post(self, url, json=None, headers=None):
        _Session.calls.append((url, json, headers))
        return _Resp(*_Session.script.pop(0))


OK = {"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}],
      "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 7}}


def run(coro):
    return asyncio.run(coro)


class GeminiProviderTests(unittest.TestCase):
    def setUp(self):
        _Session.calls, _Session.script = [], []
        self._orig = gm.aiohttp.ClientSession
        gm.aiohttp.ClientSession = _Session
        self.req = AIRequest(Role.NARRATIVE_DIRECTOR, "s", "u", max_tokens=900)

    def tearDown(self):
        gm.aiohttp.ClientSession = self._orig

    def test_gemini4_raises_output_floor_and_counts_thought_tokens(self):
        _Session.script = [(200, OK)]
        r = run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        url, body, headers = _Session.calls[0]
        self.assertTrue(url.endswith("/models/gemini-4-hydrogen:generateContent"))
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], gm.THINKING_MIN_OUTPUT)
        self.assertNotIn("thinkingConfig", body["generationConfig"])  # mặc định không gửi
        self.assertEqual(headers, {"x-goog-api-key": "k"})
        self.assertEqual((r.text, r.prompt_tokens, r.completion_tokens), ('{"ok": true}', 10, 12))

    def test_thinking_models_get_floor_but_old_models_keep_cap(self):
        _Session.script = [(200, OK), (200, OK)]
        run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-3.6-flash", timeout=5))
        run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-2.0-flash", timeout=5))
        self.assertEqual(_Session.calls[0][1]["generationConfig"]["maxOutputTokens"], gm.THINKING_MIN_OUTPUT)
        self.assertEqual(_Session.calls[1][1]["generationConfig"]["maxOutputTokens"], 900)

    def test_model_list_falls_back_on_404_and_remembers(self):
        _Session.script = [(404, '{"error": {"message": "models/a is not found"}}'), (200, OK), (200, OK)]
        p = gm.GeminiProvider()
        r = run(p.complete(self.req, api_key="k", model="a,b", timeout=5))
        self.assertEqual(r.model, "b")
        self.assertTrue(_Session.calls[0][0].endswith("/models/a:generateContent"))
        self.assertTrue(_Session.calls[1][0].endswith("/models/b:generateContent"))
        self.assertEqual(p._dead, {"a"})
        run(p.complete(self.req, api_key="k", model="a,b", timeout=5))  # lần sau đi thẳng model b
        self.assertTrue(_Session.calls[2][0].endswith("/models/b:generateContent"))

    def test_all_models_404_raises(self):
        _Session.script = [(404, "nf"), (404, "nf")]
        with self.assertRaises(ProviderError) as cm:
            run(gm.GeminiProvider().complete(self.req, api_key="k", model="a,b", timeout=5))
        self.assertEqual(cm.exception.status, 404)

    def test_non_404_error_does_not_switch_model(self):
        _Session.script = [(429, "quota")]
        with self.assertRaises(ProviderError):
            run(gm.GeminiProvider().complete(self.req, api_key="k", model="a,b", timeout=5))
        self.assertEqual(len(_Session.calls), 1)

    def test_thinking_level_sent_when_set(self):
        _Session.script = [(200, OK)]
        run(gm.GeminiProvider(thinking_level="LOW").complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        self.assertEqual(_Session.calls[0][1]["generationConfig"]["thinkingConfig"], {"thinkingLevel": "low"})

    def test_falls_back_without_thinking_if_api_rejects_it(self):
        _Session.script = [(400, "Unknown name thinkingLevel"), (200, OK)]
        p = gm.GeminiProvider(thinking_level="low")
        r = run(p.complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        self.assertEqual(len(_Session.calls), 2)
        self.assertIn("thinkingConfig", _Session.calls[0][1]["generationConfig"])
        self.assertNotIn("thinkingConfig", _Session.calls[1][1]["generationConfig"])
        self.assertFalse(p._thinking_ok)
        self.assertEqual(r.text, '{"ok": true}')
        _Session.script = [(200, OK)]  # lần sau không gửi nữa
        run(p.complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        self.assertNotIn("thinkingConfig", _Session.calls[2][1]["generationConfig"])

    def test_thought_parts_are_ignored(self):
        payload = {"candidates": [{"content": {"parts": [{"text": "đang nghĩ…", "thought": True}, {"text": "kết quả"}]}}]}
        _Session.script = [(200, payload)]
        r = run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        self.assertEqual(r.text, "kết quả")

    def test_404_is_not_retryable(self):
        _Session.script = [(404, "model not found")]
        with self.assertRaises(ProviderError) as cm:
            run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-2.0-flash", timeout=5))
        self.assertEqual(cm.exception.status, 404)
        self.assertFalse(cm.exception.retryable)

    def test_bad_key_400_is_auth_error_with_readable_message(self):
        raw = '{"error": {"code": 400, "message": "API key not valid.\\n Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}'
        _Session.script = [(400, raw)]
        with self.assertRaises(ProviderError) as cm:
            run(gm.GeminiProvider().complete(self.req, api_key="k", model="gemini-4-hydrogen", timeout=5))
        self.assertTrue(cm.exception.auth)
        self.assertIn("API key not valid", str(cm.exception))
        self.assertNotIn("{", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
