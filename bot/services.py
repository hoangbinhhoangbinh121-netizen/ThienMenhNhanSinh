"""Composition root – dựng MỘT instance duy nhất cho mỗi engine (Time, Economy, Memory, ...)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ai.manager import APIManager, build_manager
from ai.usage import AIUsageSink, sync_ai_metadata
from character.generator import CharacterGenerator
from config import Settings
from database.cache import make_cache_checked
from database import dbsync
from database.db import Database, open_database
from economy.pricing import PricingService
from economy.wallet import WalletService
from fate.causality import CausalityEngine
from inheritance.claims import DiSanService
from inheritance.extractor import LegacyExtractor
from inheritance.library import LibraryService
from inheritance.loadout import LoadoutService
from memory.keeper import MemoryKeeper
from narrative.director import NarrativeDirector
from npc.brain import NPCBrain
from security.ratelimit import RateLimiter
from simulation.engine import SimulationEngine
from simulation.resolver import Resolver
from simulation.time_engine import TimeEngine
from simulation.validator import ProposalValidator
from simulation.world_events import WorldEventEngine
from worlds.shared.compatibility import CompatibilityEngine
from worlds.shared.sync import sync_registry
from worlds.shared.world_registry import WorldRegistry


@dataclass
class Services:
    settings: Settings
    db: Database
    cache: Any
    registry: WorldRegistry
    wallet: WalletService
    pricing: PricingService
    time: TimeEngine
    ai: APIManager
    compat: CompatibilityEngine
    library: LibraryService
    loadout: LoadoutService
    disan: DiSanService
    engine: SimulationEngine
    limiter: RateLimiter

    async def close(self) -> None:
        await self.cache.close()
        await self.db.close()


async def build_services(settings: Settings) -> Services:
    db = open_database(settings.database_url)
    if getattr(db, "is_sqlite", False):
        await dbsync.restore_on_startup(db.path, settings.db_restore_url, settings.db_restore_mode)
    await db.connect()
    await db.apply_schema()
    cache = await make_cache_checked(settings.redis_url)
    registry = WorldRegistry().discover()
    await sync_registry(db, registry)

    wallet = WalletService(db, starter=settings.starter_linh_thach)
    released = await wallet.release_stale_pending(900)  # giữ chỗ mồ côi sau khi khởi động lại
    pricing = PricingService(registry)
    row = await db.fetchrow("SELECT value FROM config_overrides WHERE key='world_costs'")
    if row:
        for k, v in row["value"].items():
            if registry.has(k):
                pricing.overrides[k] = int(v)

    ai = build_manager(settings, usage_sink=AIUsageSink(db))
    await sync_ai_metadata(db, ai)

    tm, compat = TimeEngine(), CompatibilityEngine()
    library = LibraryService(db, registry)
    loadout = LoadoutService(db, library, registry, pricing, compat)
    validator = ProposalValidator(registry, tm)
    engine = SimulationEngine(
        db=db, cache=cache, registry=registry, wallet=wallet, pricing=pricing, time=tm, validator=validator, resolver=Resolver(registry),
        director=NarrativeDirector(ai, registry, validator), generator=CharacterGenerator(registry), npc_brain=NPCBrain(registry),
        world_events=WorldEventEngine(), memory=MemoryKeeper(db), causality=CausalityEngine(db), loadout=loadout, library=library,
        extractor=LegacyExtractor(db, registry), min_turns_for_reward=settings.min_turns_for_reward, daily_reward_cap=settings.daily_reward_cap)
    svc = Services(settings, db, cache, registry, wallet, pricing, tm, ai, compat, library, loadout, DiSanService(db, library, registry), engine, RateLimiter(cache))
    svc.released_holds = released  # type: ignore[attr-defined]
    return svc
