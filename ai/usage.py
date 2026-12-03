"""Ghi log AI vào PostgreSQL (không bao giờ lưu API key – chỉ dấu vân tay)."""
from __future__ import annotations

import json
import logging

from ai.manager import APIManager
from ai.prompts import PROMPTS
from database.db import Database

log = logging.getLogger(__name__)


class AIUsageSink:
    def __init__(self, db: Database):
        self.db = db

    async def __call__(self, e: dict) -> None:
        k = e["kind"]
        if k == "usage":
            await self.db.execute(
                """INSERT INTO ai_usage_logs(provider, model, role, prompt_tokens, completion_tokens, cost_usd, latency_ms, ok)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8)""", e["provider"], e["model"], e["role"], e.get("prompt_tokens", 0), e.get("completion_tokens", 0),
                round(e.get("cost_usd", 0.0), 6), e.get("latency_ms", 0), e.get("ok", True))
        elif k == "fallback":
            await self.db.execute("INSERT INTO ai_fallback_logs(request_id, from_provider, to_provider, reason) VALUES($1,$2,$3,$4)",
                                  e["request_id"], e["from"], e["to"], (e.get("reason") or "")[:300])
        elif k == "request_failed":
            await self.db.execute("INSERT INTO ai_request_logs(request_id, role, status, error) VALUES($1,$2,'failed',$3)",
                                  e["request_id"], e["role"], json.dumps(e["errors"], ensure_ascii=False)[:1000])


async def sync_ai_metadata(db: Database, ai: APIManager) -> None:
    async with db.transaction() as conn:
        for prio, rt in enumerate(ai.runtimes):
            await conn.execute(
                """INSERT INTO ai_providers(name, kind, base_url, default_model, enabled, priority) VALUES($1,$2,$3,$4,$5,$6)
                   ON CONFLICT (name) DO UPDATE SET default_model=EXCLUDED.default_model, priority=EXCLUDED.priority""",
                rt.name, type(rt.provider).__name__, getattr(rt.provider, "base_url", None), rt.model, rt.enabled, prio)
            await conn.execute("INSERT INTO ai_models(provider, model, price_in, price_out) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING", rt.name, rt.model, rt.price_in, rt.price_out)
            for ks in rt.keys.keys:
                await conn.execute("INSERT INTO ai_key_metadata(fingerprint, provider, label) VALUES($1,$2,$3) ON CONFLICT DO NOTHING", ks.fp, rt.name, f"{rt.name}-{ks.fp}")
        for name, (ver, tpl) in PROMPTS.items():
            await conn.execute("INSERT INTO ai_prompt_versions(name, version, template) VALUES($1,$2,$3) ON CONFLICT DO NOTHING", name, ver, tpl)
