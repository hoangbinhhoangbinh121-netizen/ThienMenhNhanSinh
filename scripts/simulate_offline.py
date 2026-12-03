"""Chạy thử logic mô phỏng KHÔNG cần Discord/DB: sinh nhân vật → AI giả lập → validator → resolver, lặp nhiều lượt.
Dùng để kiểm tra cân bằng và phát hiện lỗi logic:  python scripts/simulate_offline.py [world_key] [số_lượt]"""
import asyncio
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai.base import AIRequest, Role
from ai.manager import APIManager, KeyPool, ProviderRuntime, TokenBucket
from ai.providers.mock import MockProvider
from character.generator import CharacterGenerator
from character.models import YEAR_SECONDS, CharacterState
from simulation.resolver import Resolver
from simulation.time_engine import TimeEngine
from simulation.validator import ProposalValidator, VContext
from worlds.shared.world_registry import WorldRegistry


async def run(world: str, turns: int, seed: int) -> None:
    reg = WorldRegistry().discover()
    p, ad = reg.get(world).profile, reg.get(world).adapter
    nl = CharacterGenerator(reg).roll(world, "thuong", seed=seed)
    c = nl.character
    ch = CharacterState("c", "l", 1, c["name"], c["gender"], c["race"], c["identity"], location=c["location"], realm_rank=c["realm_rank"],
                        stats=dict(c["stats"]), wealth=dict(c["wealth"]), lifespan_years=c["lifespan_years"], age_seconds=nl.start_age_years * YEAR_SECONDS)
    ai = APIManager([ProviderRuntime("mock", MockProvider(), "m", KeyPool(["x"]), bucket=TokenBucket(100000), is_mock=True)])
    val, res = ProposalValidator(reg, TimeEngine()), Resolver(reg)
    rng = random.Random(seed)
    for t in range(turns):
        meta = {"kind": "turn", "seed": seed + t, "location": ch.location, "stat_keys": list(p.all_stats()), "has_power": bool(p.power_system),
                "progress": ch.progress, "currency": p.base_currency.key}
        raw, _ = await ai.complete_json(AIRequest(Role.NARRATIVE_DIRECTOR, "", "", meta=meta))
        out = val.validate(raw, VContext(world, ch, set(), ch.lifespan_years * YEAR_SECONDS))
        r = res.resolve(world, "thuong", ch, out, rng)
        for k, d in out.stat_deltas.items():
            ch.stats[k] = max(0, min(100, ch.stats[k] + d))
        for k, d in out.wealth_deltas.items():
            ch.wealth[k] = ch.wealth.get(k, 0) + d
        ch.age_seconds += out.time_cost_seconds
        ch.realm_rank, ch.progress, ch.realm_stage, ch.lifespan_years = r.new_rank, r.new_progress, r.new_stage, r.lifespan_years
        if r.died:
            print(f"[{world}] {c['name']} chết ở lượt {t + 1}, tuổi {ch.age_years}: {r.death_cause} → {r.ending_type}; cảnh giới: {ad.format_realm(ch.realm_rank)}")
            return
    print(f"[{world}] {c['name']} sống sót {turns} lượt, tuổi {ch.age_years}/{ch.lifespan_years}; cảnh giới: {ad.format_realm(ch.realm_rank, ch.realm_stage)}; của cải: {ad.format_wealth(ch.wealth)}")


if __name__ == "__main__":
    worlds = [sys.argv[1]] if len(sys.argv) > 1 else WorldRegistry().discover().keys()
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    for w in worlds:
        asyncio.run(run(w, n, 11))
