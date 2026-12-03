import asyncio
import unittest

from ai.base import AIRequest, AIResponse, AIUnavailable, Provider, ProviderError, Role
from ai.jsonutil import extract_json
from ai.manager import APIManager, KeyPool, ProviderRuntime, CircuitBreaker, TokenBucket


class Flaky(Provider):
    def __init__(self, name, script):
        self.name, self.script, self.calls, self.keys_seen = name, list(script), 0, []

    async def complete(self, req, *, api_key, model, timeout):
        self.calls += 1
        self.keys_seen.append(api_key)
        step = self.script.pop(0) if self.script else "ok"
        if isinstance(step, ProviderError):
            raise step
        return AIResponse('{"narrative": "hi"}' if step == "ok" else step, self.name, model, 10, 5, 1)


async def nosleep(_):
    return None


def rt(name, script, keys=("k1",), **kw):
    return ProviderRuntime(name, Flaky(name, script), "m", KeyPool(list(keys)), max_retries=kw.pop("max_retries", 1), **kw)


REQ = AIRequest(Role.NARRATIVE_DIRECTOR, "s", "u")


class ManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_fallback_to_next_provider(self):
        a = rt("a", [ProviderError("boom", status=500)] * 5)
        b = rt("b", [])
        m = APIManager([a, b], sleep=nosleep)
        r = await m.complete(REQ)
        self.assertEqual(r.provider, "b")
        self.assertEqual(a.provider.calls, 2)  # 1 lần + 1 retry

    async def test_all_fail_raises_unavailable(self):
        m = APIManager([rt("a", [ProviderError("x", status=500)] * 9)], sleep=nosleep)
        with self.assertRaises(AIUnavailable):
            await m.complete(REQ)

    async def test_auth_error_disables_key_and_rotates(self):
        a = rt("a", [ProviderError("no", status=401, retryable=False, auth=True)], keys=("bad", "good"), max_retries=2)
        m = APIManager([a], sleep=nosleep)
        r = await m.complete(REQ)
        self.assertEqual(r.provider, "a")
        self.assertEqual(a.provider.keys_seen, ["bad", "good"])
        self.assertTrue(a.keys.keys[0].disabled)

    async def test_rate_limited_key_cools_down(self):
        a = rt("a", [ProviderError("slow", status=429, retry_after=60)], keys=("k1", "k2"), max_retries=2)
        m = APIManager([a], sleep=nosleep)
        await m.complete(REQ)
        self.assertGreater(a.keys.keys[0].cooldown_until, 0)

    async def test_circuit_breaker_opens(self):
        a = rt("a", [ProviderError("x", status=500)] * 50, max_retries=0)
        a.breaker = CircuitBreaker(threshold=2, reset_after=999)
        b = rt("b", [])
        m = APIManager([a, b], sleep=nosleep)
        for _ in range(4):
            await m.complete(REQ)
        self.assertEqual(a.breaker.state, "open")
        self.assertEqual(a.provider.calls, 2)

    async def test_json_repair_and_role_preference(self):
        a = rt("a", ["not json", '{"x": 1}'])
        b = rt("b", [])
        m = APIManager([a, b], role_provider={"narrative_director": "b"}, sleep=nosleep)
        data, resp = await m.complete_json(REQ)
        self.assertEqual(resp.provider, "b")
        m2 = APIManager([rt("a", ["garbage", '{"x": 1}'])], sleep=nosleep)
        data, _ = await m2.complete_json(REQ)
        self.assertEqual(data, {"x": 1})

    async def test_mock_is_last_resort_and_usage_tracked(self):
        from ai.providers.mock import MockProvider
        events = []

        async def sink(e):
            events.append(e)

        mock = ProviderRuntime("mock", MockProvider(), "mock", KeyPool(["m"]), is_mock=True)
        a = rt("a", [ProviderError("x", status=500)] * 9, max_retries=0)
        m = APIManager([mock, a], usage_sink=sink, sleep=nosleep)
        r = await m.complete(AIRequest(Role.NARRATIVE_DIRECTOR, "s", "u", meta={"kind": "ping"}))
        self.assertEqual(r.provider, "mock")
        self.assertTrue(any(e["kind"] == "fallback" for e in events))
        self.assertTrue(any(e["kind"] == "usage" and e["ok"] for e in events))
        self.assertEqual(m.status()[1]["calls"] if m.status()[1]["mock"] else m.status()[0]["calls"], 1)


class JsonTests(unittest.TestCase):
    def test_extract(self):
        self.assertEqual(extract_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(extract_json('Đây: {"a": {"b": "}"}} cảm ơn'), {"a": {"b": "}"}})
        with self.assertRaises(ValueError):
            extract_json("không có json")

    def test_bucket(self):
        b = TokenBucket(2)
        self.assertTrue(b.take() and b.take())
        self.assertFalse(b.take())


if __name__ == "__main__":
    unittest.main()
