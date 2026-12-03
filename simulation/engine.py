"""Simulation Engine – điều phối toàn bộ vòng đời một nhân sinh.

Nguyên tắc: AI chỉ ĐỀ XUẤT; engine kiểm duyệt (validator), tung xúc xắc (resolver) và là bên DUY NHẤT ghi vào DB, trong transaction.
"""
from __future__ import annotations

import logging
import random
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any


from ai.base import AIUnavailable
from character.generator import CharacterGenerator, NewLife
from character.models import YEAR_SECONDS, CharacterState
from database.cache import LockBusy
from database.db import UNIQUE_VIOLATIONS, Database
from economy.pricing import DIFFICULTIES, PricingService
from economy.rewards import RewardInput, compute_reward
from economy.wallet import InsufficientFunds, WalletService
from fate.causality import CausalityEngine
from fate.engine import due_threads
from inheritance.extractor import LegacyExtractor
from inheritance.library import LibraryService
from inheritance.loadout import LoadoutService
from achievements.service import ACHIEVEMENTS, evaluate as eval_achievements
from memory.keeper import MemoryKeeper
from narrative.director import NarrativeDirector
from npc.brain import NPCBrain, NpcSnapshot
from security.sanitize import clean_free_text
from simulation.proposals import ValidatedOutcome
from simulation.resolver import Resolver, Resolution
from simulation.time_engine import MONTH, TimeEngine
from simulation.validator import ProposalValidator, VContext
from simulation.world_events import WorldEventEngine
from worlds.shared.compatibility import Level
from worlds.shared.world_registry import WorldRegistry

log = logging.getLogger(__name__)
FORMS = {
    "random": "Chuyển thế ngẫu nhiên", "with_memory": "Chuyển thế có ký ức", "with_talent": "Chuyển thế có thiên phú",
    "other_era": "Chuyển thế vào thời đại khác", "other_world": "Chuyển thế vào thế giới khác", "with_legacy": "Chuyển thế có di sản",
}
NEEDS_PREVIOUS = {"with_memory", "with_talent", "other_era", "other_world"}


class SimulationError(Exception):
    """Lỗi nghiệp vụ có thông điệp thân thiện với người chơi."""


@dataclass
class CreationPreview:
    token: str
    user_id: int
    world_key: str
    difficulty: str
    form: str
    cost: int
    newlife: dict
    previous_lifetime_id: str | None = None
    past_memory: str | None = None
    carry: list[dict] = field(default_factory=list)  # [{table, asset_uid, name, level, ratio, reasons}]
    warnings: list[str] = field(default_factory=list)


@dataclass
class TurnResult:
    lifetime_id: str
    turn: int
    narrative: str
    choices: list[dict]
    age_text: str
    calendar: str
    time_spent: str
    notes: list[str] = field(default_factory=list)
    world_notes: list[str] = field(default_factory=list)
    died: bool = False
    final: dict | None = None
    provider: str = ""


class SimulationEngine:
    def __init__(self, *, db: Database, cache, registry: WorldRegistry, wallet: WalletService, pricing: PricingService,
                 time: TimeEngine, validator: ProposalValidator, resolver: Resolver, director: NarrativeDirector,
                 generator: CharacterGenerator, npc_brain: NPCBrain, world_events: WorldEventEngine, memory: MemoryKeeper,
                 causality: CausalityEngine, loadout: LoadoutService, library: LibraryService, extractor: LegacyExtractor,
                 min_turns_for_reward: int = 10, daily_reward_cap: int = 20_000):
        self.db, self.cache, self.registry, self.wallet, self.pricing = db, cache, registry, wallet, pricing
        self.time, self.validator, self.resolver, self.director, self.gen = time, validator, resolver, director, generator
        self.npc_brain, self.world_events, self.memory, self.causality = npc_brain, world_events, memory, causality
        self.loadout, self.library, self.extractor = loadout, library, extractor
        self.min_turns, self.daily_cap = min_turns_for_reward, daily_reward_cap

    # ═════════════════════════ TẠO NHÂN SINH ═════════════════════════
    async def _world_row(self, key: str):
        r = await self.db.fetchrow("SELECT world_id, current_version, enabled FROM worlds WHERE world_key=$1", key)
        if r is None or not r["enabled"]:
            raise SimulationError("Thế giới này hiện không mở.")
        return r

    async def previous_lifetime(self, user_id: int):
        return await self.db.fetchrow(
            """SELECT l.*, w.world_key, w.name AS world_name FROM lifetimes l JOIN worlds w USING(world_id)
               WHERE l.user_id=$1 AND l.status='ended' ORDER BY l.ended_at DESC LIMIT 1""", user_id)

    async def preview_creation(self, user_id: int, world_key: str, difficulty: str, *, era: str | None = None, race: str | None = None,
                               identity: str | None = None, form: str = "random", seed: int | None = None,
                               token: str | None = None) -> CreationPreview:
        if difficulty not in DIFFICULTIES:
            raise SimulationError("Độ khó không hợp lệ.")
        if form not in FORMS:
            raise SimulationError("Hình thức chuyển thế không hợp lệ.")
        await self._world_row(world_key)
        await self.wallet.ensure_user(user_id)
        if await self.db.fetchval("SELECT 1 FROM lifetimes WHERE user_id=$1 AND status='active'", user_id):
            raise SimulationError("Bạn đang có một nhân sinh diễn ra. Dùng /nhansinh tieptuc hoặc /nhansinh ketthuc.")
        prev = await self.previous_lifetime(user_id)
        if form in NEEDS_PREVIOUS and prev is None:
            raise SimulationError("Hình thức chuyển thế này cần bạn đã trải qua ít nhất một nhân sinh.")
        if form == "other_world" and prev and prev["world_key"] == world_key:
            raise SimulationError("Chuyển thế vào thế giới khác: hãy chọn thế giới khác với kiếp trước.")
        nl = self.gen.roll(world_key, difficulty, era=era, race=race, identity=identity, seed=seed)
        if form == "other_era" and prev and nl.era == prev["era"] and len(self.registry.get(world_key).profile.eras) > 1:
            nl = self.gen.roll(world_key, difficulty, era=next(e for e in self.registry.get(world_key).profile.eras if e != prev["era"]),
                               race=race, identity=identity, seed=nl.seed)
        pv = CreationPreview(token or uuid.uuid4().hex, user_id, world_key, difficulty, form, self.pricing.cost(world_key, difficulty, form),
                             nl.to_dict(), str(prev["lifetime_id"]) if prev else None)
        if form == "with_memory" and prev:
            pv.past_memory = f"Kiếp trước ở {prev['world_name']}: {prev['ending_summary'] or 'một đời đã khép lại'}"
        if form == "with_talent" and prev:
            await self._apply_past_talent(pv, nl, str(prev["lifetime_id"]), prev["world_key"])
        if form == "with_legacy":
            entries, warns = await self.loadout.plan(user_id, world_key, difficulty)
            if not entries:
                raise SimulationError("Bộ truyền thừa trống hoặc không tương thích với thế giới này. Dùng /truyenthua cauhinh.")
            pv.carry = [{"table": e.table, "asset_uid": str(e.asset["asset_uid"]), "name": e.asset["name"], "level": int(e.compat.level),
                         "label": e.compat.label, "ratio": e.compat.power_ratio, "reasons": e.compat.reasons} for e in entries]
            pv.warnings = warns
        pv.newlife = nl.to_dict()
        await self.cache.set_json(f"preview:{pv.token}", asdict(pv), ttl=900)
        return pv

    async def _apply_past_talent(self, pv: CreationPreview, nl: NewLife, prev_id: str, prev_world: str) -> None:
        rows = await self.db.fetch(
            """SELECT t.name, t.data FROM character_traits t JOIN characters c USING(character_id)
               WHERE c.lifetime_id=$1 AND t.kind='talent'""", prev_id)
        best = max(rows, key=lambda r: sum(abs(v) for v in (r["data"] or {}).get("mods", {}).values()), default=None)
        if best is None:
            return
        mods = (best["data"] or {}).get("mods", {})
        if prev_world == nl.world_key:  # cùng thế giới: thiên phú trở lại ở 50% cường độ
            for k, v in mods.items():
                nl.character["stats"][k] = max(3, min(95, nl.character["stats"].get(k, 40) + v // 2))
            nl.character["traits"].append({"kind": "talent", "key": "past_talent", "name": f"Thiên phú kiếp trước: {best['name']}", "mods": {k: v // 2 for k, v in mods.items()}})
        else:  # khác thế giới: chỉ còn là ký ức
            pv.past_memory = (pv.past_memory or "") + f" Ký ức mơ hồ về thiên phú «{best['name']}»."

    async def confirm_creation(self, user_id: int, token: str) -> dict:
        try:
            async with self.cache.lock(f"user:{user_id}", ttl=180, wait=3):
                return await self._confirm(user_id, token)
        except LockBusy:
            raise SimulationError("Yêu cầu của bạn đang được xử lý, vui lòng đợi.") from None

    async def _confirm(self, user_id: int, token: str) -> dict:
        done = await self.db.fetchrow("SELECT lifetime_id FROM lifetimes WHERE creation_token=$1 AND user_id=$2", token, user_id)
        if done:  # bấm lại sau khi đã tạo xong: trả nhân sinh cũ, KHÔNG trừ tiền lần nữa
            return {"lifetime_id": str(done["lifetime_id"]), "already": True}
        raw = await self.cache.get_json(f"preview:{token}")
        if not raw or raw["user_id"] != user_id:
            raise SimulationError("Bản xem trước đã hết hạn. Hãy dùng /nhansinh batdau lại.")
        pv = CreationPreview(**raw)
        wrow = await self._world_row(pv.world_key)
        nl = NewLife.from_dict(pv.newlife)
        cost = self.pricing.cost(pv.world_key, pv.difficulty, pv.form)
        lifetime_id = str(uuid.uuid4())
        # Lần thử đầu dùng life:{token}; nếu giao dịch đó đã bị hoàn tác (AI lỗi) thì lần bấm lại dùng life:{token}:{n} để không dính "đã bị hoàn tác".
        n_rb = await self.db.fetchval("SELECT COUNT(*) FROM wallet_transactions WHERE idempotency_key LIKE $1 AND status='rolled_back'", f"life:{token}%") or 0
        idem_key = f"life:{token}" if not n_rb else f"life:{token}:{n_rb}"
        try:
            tx = await self.wallet.reserve(user_id, cost, idem_key=idem_key, reason=f"Khởi tạo nhân sinh – {self.registry.get(pv.world_key).profile.name}",
                                           ref_type="lifetime", ref_id=lifetime_id, meta={"world": pv.world_key, "difficulty": pv.difficulty, "form": pv.form})
        except InsufficientFunds as e:
            raise SimulationError(f"Không đủ Linh Thạch: cần {e.need:,}, khả dụng {e.available:,} (đơn vị Hạ phẩm).") from None
        try:
            p = self.registry.get(pv.world_key).profile
            ch = nl.character
            brief = {"location": ch["location"], "identity": next(i.name for i in p.identities if i.key == ch["identity"]),
                     "race": p.race(ch["race"]).name, "family": nl.family_text, "era": nl.era, "ten": ch["name"], "tuoi_bat_dau": nl.start_age_years}
            opening = await self.director.opening(pv.world_key, brief, nl.seed)
            choices = self.validator.validate({"narrative": opening.get("narrative"), "choices": opening.get("choices")},
                                              VContext(pv.world_key, _stub_char(user_id), set(), 10**12)).choices
            narrative = str(opening.get("narrative") or "")[:2500]
            async with self.db.transaction() as conn:
                await self._insert_life(conn, lifetime_id, pv, nl, wrow, tx.tx_id, cost, narrative, choices, opening.get("memory"), token)
                await self.wallet.commit(tx.tx_id, conn=conn)  # trừ tiền CÙNG transaction với việc tạo nhân sinh
        except BaseException as e:
            await self.wallet.rollback(tx.tx_id)
            await self.cache.delete(f"preview:{token}") if isinstance(e, UNIQUE_VIOLATIONS) else None
            if isinstance(e, UNIQUE_VIOLATIONS):
                raise SimulationError("Bạn đã có một nhân sinh đang diễn ra.") from None
            if isinstance(e, AIUnavailable):
                raise SimulationError("Hệ thống AI tạm thời không phản hồi. Linh Thạch của bạn chưa bị trừ – hãy thử lại sau ít phút.") from None
            raise
        await self.cache.delete(f"preview:{token}")
        return {"lifetime_id": lifetime_id, "already": False}

    async def _insert_life(self, conn, lifetime_id: str, pv: CreationPreview, nl: NewLife, wrow, tx_id: int, cost: int,
                           narrative: str, choices: list[dict], memory: str | None, token: str) -> None:
        p = self.registry.get(pv.world_key).profile
        adapter = self.registry.get(pv.world_key).adapter
        ch = nl.character
        start = nl.start_age_years * YEAR_SECONDS
        scene = {"narrative": narrative, "choices": choices}
        await conn.execute(
            """INSERT INTO lifetimes(lifetime_id, user_id, world_id, world_version, difficulty, era, era_start_year, form, previous_lifetime_id, cost,
                                     wallet_tx_id, creation_token, seed, current_seconds, state)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)""",
            lifetime_id, pv.user_id, wrow["world_id"], wrow["current_version"], pv.difficulty, nl.era, nl.era_start_year, pv.form,
            pv.previous_lifetime_id, cost, tx_id, token, nl.seed, start, {"scene": scene})
        cid = await conn.fetchval(
            """INSERT INTO characters(lifetime_id, name, gender, race, identity, location, wealth, lifespan_years, backstory)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING character_id""",
            lifetime_id, ch["name"], ch["gender"], ch["race"], ch["identity"], ch["location"], ch["wealth"], ch["lifespan_years"], ch["backstory"])
        cid = str(cid)
        await conn.executemany("INSERT INTO character_stats VALUES($1,$2,$3)", [(cid, k, int(v)) for k, v in ch["stats"].items()])
        await conn.executemany("INSERT INTO character_traits(character_id, kind, trait_key, name, data) VALUES($1,$2,$3,$4,$5)",
                               [(cid, t["kind"], t["key"], t["name"], t) for t in ch["traits"]])
        await conn.execute("INSERT INTO character_cultivation(character_id, power_system, realm_rank, realm_stage, progress) VALUES($1,$2,$3,1,0)",
                           cid, p.power_system.key if p.power_system else None, ch["realm_rank"])
        for it in nl.inventory:
            await conn.execute("INSERT INTO character_inventory(character_id, item_id, name, category, grade, quantity, source) VALUES($1,$2,$3,$4,$5,$6,'origin')",
                               cid, it["item_id"], it["name"], it["category"], it["grade"], it["quantity"])
        # thế lực, NPC, định mệnh
        await conn.executemany("INSERT INTO lifetime_factions(lifetime_id, faction_key, name, tier_key, power) VALUES($1,$2,$3,$4,$5)",
                               [(lifetime_id, f["faction_key"], f["name"], f["tier_key"], f["power"]) for f in nl.factions])
        rng = random.Random(nl.seed ^ 0x5EED)
        for n in nl.npcs:
            life_y = adapter.lifespan_years(n["race"], n["realm_rank"])
            span = int(life_y * YEAR_SECONDS * rng.uniform(0.85, 1.15))
            nid = await conn.fetchval(
                """INSERT INTO npcs(lifetime_id, name, gender, race, identity, role, relation_to_player, personality, goals, location, faction_key,
                                    realm_rank, born_seconds, lifespan_seconds) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14) RETURNING npc_id""",
                lifetime_id, n["name"], n["gender"], n["race"], n["identity"], n["role"], n["relation"], n["personality"], n["goals"], ch["location"],
                n["faction_key"], n["realm_rank"], start - n["age_years"] * YEAR_SECONDS, span)
            await conn.execute("INSERT INTO character_relations VALUES($1,$2,$3,$4)", cid, nid, n["relation"], n["affinity"])
            await conn.execute("INSERT INTO npc_lifecycle(npc_id, last_tick_seconds) VALUES($1,$2)", nid, start)
        await conn.executemany("INSERT INTO fate_records(lifetime_id, thread_key, kind, trigger_age_years, description) VALUES($1,$2,$3,$4,$5)",
                               [(lifetime_id, t["thread_key"], t["kind"], t["trigger_age_years"], t["description"]) for t in nl.fate])
        await conn.execute("INSERT INTO simulation_choices(lifetime_id, turn, narrative, options) VALUES($1,0,$2,$3)", lifetime_id, narrative, choices)
        await conn.execute("INSERT INTO simulation_costs(lifetime_id, wallet_tx_id, amount, breakdown) VALUES($1,$2,$3,$4)",
                           lifetime_id, tx_id, cost, {"world": pv.world_key, "difficulty": pv.difficulty, "form": pv.form})
        await conn.execute("INSERT INTO character_history(character_id, turn, game_seconds, summary) VALUES($1,0,$2,$3)", cid, start, f"Khởi đầu: {narrative[:200]}")
        await self.memory.remember("character", cid, start, memory or "Khởi đầu một đời mới.", importance=5, tag="start", conn=conn)
        if pv.past_memory:
            await self.memory.remember("character", cid, start, pv.past_memory, importance=7, tag="past_life", conn=conn)
        await conn.execute("UPDATE player_profiles SET lifetimes_started = lifetimes_started + 1 WHERE user_id=$1", pv.user_id)
        # chuyển thế + truyền thừa
        if pv.form != "random":
            await conn.execute("INSERT INTO reincarnation_records(user_id, lifetime_id, previous_lifetime_id, form, detail) VALUES($1,$2,$3,$4,$5)",
                               pv.user_id, lifetime_id, pv.previous_lifetime_id, pv.form, {"carry": [c["name"] for c in pv.carry]})
        for c in pv.carry:
            await self._carry(conn, pv, lifetime_id, cid, c, start)

    async def _carry(self, conn, pv: CreationPreview, lifetime_id: str, cid: str, c: dict, start: int) -> None:
        a = await self.library.get(pv.user_id, c["table"], c["asset_uid"], conn=conn)
        if not a or a["status"] != "owned":
            return
        level, ratio, uid = Level(c["level"]), c["ratio"], c["asset_uid"]
        origin = {"origin_asset_uid": uid, "power_ratio": ratio, "origin_world": a["world_key"]}
        kind = a["kind"]
        if level >= Level.PARTIAL:
            if kind == "item":
                await conn.execute("""INSERT INTO character_inventory(character_id, item_id, name, category, grade, quantity, source, meta)
                                      VALUES($1,$2,$3,$4,$5,$6,'inherited',$7)""", cid, a["asset_key"], a["name"], a["category"] or "di_vat", a["grade"], a["quantity"], origin)
                await conn.execute("UPDATE player_artifacts SET status='carried', locked_lifetime_id=$2 WHERE asset_uid=$1", uid, lifetime_id)
            elif kind in ("physique", "bloodline"):
                await conn.execute("INSERT INTO character_traits(character_id, kind, trait_key, name, data) VALUES($1,$2,$3,$4,$5)",
                                   cid, kind, a["asset_key"].split(":")[-1], a["name"], {**origin, "grade": a["grade"]})
            else:
                await conn.execute("""INSERT INTO character_skills(character_id, skill_key, name, kind, grade, grade_name, layers, payload) VALUES($1,$2,$3,$4,$5,$6,$7,$8)
                                      ON CONFLICT DO NOTHING""", cid, a["asset_key"], a["name"], kind, a["grade"], a["grade_name"], (a["payload"] or {}).get("layers", 1), origin)
        elif level == Level.KNOWLEDGE_ONLY:
            await conn.execute("""INSERT INTO character_skills(character_id, skill_key, name, kind, grade, payload) VALUES($1,$2,$3,'tri_thuc',0,$4) ON CONFLICT DO NOTHING""",
                               cid, f"{pv.world_key}:tri_thuc_{uuid.uuid4().hex[:8]}", f"Tri thức về «{a['name']}»", {**origin, "converted": True})
        else:
            await self.memory.remember("character", cid, start, f"Ký ức mơ hồ về «{a['name']}» từ một kiếp xa xưa.", importance=6, tag="past_life", conn=conn)
        await conn.execute("INSERT INTO inheritance_records(lifetime_id, user_id, asset_uid, asset_kind, asset_name, compat_level, power_ratio, detail) VALUES($1,$2,$3,$4,$5,$6,$7,$8)",
                           lifetime_id, pv.user_id, uid, kind, a["name"], Level(level).name, ratio, {"reasons": c.get("reasons", [])})

    # ═════════════════════════ TRUY VẤN TRẠNG THÁI ═════════════════════════
    async def active_lifetime(self, user_id: int):
        return await self.db.fetchrow(
            "SELECT l.*, w.world_key, w.name AS world_name FROM lifetimes l JOIN worlds w USING(world_id) WHERE l.user_id=$1 AND l.status='active'", user_id)

    async def load_state(self, lifetime_id: str, conn=None) -> CharacterState:
        c = await self.db.fetchrow("SELECT c.*, l.user_id, l.current_seconds FROM characters c JOIN lifetimes l USING(lifetime_id) WHERE c.lifetime_id=$1", lifetime_id, conn=conn)
        cid = str(c["character_id"])
        stats = {r["stat_key"]: r["value"] for r in await self.db.fetch("SELECT stat_key, value FROM character_stats WHERE character_id=$1", cid, conn=conn)}
        cu = await self.db.fetchrow("SELECT * FROM character_cultivation WHERE character_id=$1", cid, conn=conn)
        traits = [dict(r) for r in await self.db.fetch("SELECT kind, trait_key, name, data FROM character_traits WHERE character_id=$1", cid, conn=conn)]
        inv = [dict(r) for r in await self.db.fetch(
            "SELECT item_uid, item_id, name, category, grade, quantity, source FROM character_inventory WHERE character_id=$1 AND status='owned' AND quantity>0", cid, conn=conn)]
        skills = [dict(r) for r in await self.db.fetch("SELECT skill_key, name, kind, grade, grade_name, layers, level FROM character_skills WHERE character_id=$1", cid, conn=conn)]
        return CharacterState(cid, lifetime_id, c["user_id"], c["name"], c["gender"], c["race"], c["identity"], c["profession"], c["faction"], c["location"],
                              cu["realm_rank"], cu["realm_stage"], float(cu["progress"]), stats, dict(c["wealth"] or {}), traits, skills, inv, c["alive"],
                              c["current_seconds"], c["lifespan_years"])

    async def scene(self, user_id: int) -> dict | None:
        life = await self.active_lifetime(user_id)
        if not life:
            return None
        ch = await self.load_state(str(life["lifetime_id"]))
        return {"life": dict(life), "character": ch, "scene": (life["state"] or {}).get("scene", {}),
                "age_text": self.time.format_age(life["current_seconds"]), "calendar": self.time.calendar(life["current_seconds"], life["era_start_year"])}

    # ═════════════════════════ LƯỢT CHƠI ═════════════════════════
    async def take_turn(self, user_id: int, *, choice_index: int | None = None, free_text: str | None = None) -> TurnResult:
        life = await self.active_lifetime(user_id)
        if not life:
            raise SimulationError("Bạn chưa có nhân sinh nào đang diễn ra. Dùng /nhansinh batdau.")
        lid = str(life["lifetime_id"])
        try:
            async with self.cache.lock(f"life:{lid}", ttl=180, wait=2):
                return await self._turn(user_id, lid, choice_index, free_text)
        except LockBusy:
            raise SimulationError("Lượt trước của bạn vẫn đang được xử lý, vui lòng đợi giây lát.") from None

    async def _turn(self, user_id: int, lid: str, choice_index: int | None, free_text: str | None) -> TurnResult:
        life = await self.active_lifetime(user_id)
        if not life or str(life["lifetime_id"]) != lid:
            raise SimulationError("Nhân sinh này đã kết thúc.")
        turn = life["turns"]
        scene = (life["state"] or {}).get("scene", {})
        if choice_index is not None:
            choices = scene.get("choices", [])
            if not 0 <= choice_index < len(choices):
                raise SimulationError("Lựa chọn không hợp lệ (có thể bạn bấm vào cảnh cũ).")
            action = choices[choice_index]["text"]
        else:
            action = clean_free_text(free_text or "")
            if len(action) < 3:
                raise SimulationError("Hãy mô tả hành động của bạn (ít nhất vài chữ).")
        wkey = life["world_key"]
        ch = await self.load_state(lid)
        npcs = await self._npc_context(lid, ch)
        causes = await self.causality.due(lid, life["current_seconds"])
        fates = [dict(r) for r in await self.db.fetch("SELECT * FROM fate_records WHERE lifetime_id=$1", lid)]
        due_fate = due_threads(fates, ch.age_years)
        ctx = await self._context(life, ch, npcs, causes, due_fate, action)

        # AI chỉ đề xuất – nếu lỗi, KHÔNG ghi gì cả
        try:
            raw, provider = await self.director.propose_turn(wkey, ctx, action, seed=life["seed"] + turn)
        except AIUnavailable:
            raise SimulationError("Hệ thống AI tạm thời không phản hồi. Lượt này chưa được tính – hãy thử lại sau ít phút.") from None
        out = self.validator.validate(raw, VContext(wkey, ch, {n["id"] for n in npcs}, ch.lifespan_years * YEAR_SECONDS))
        rng = random.Random(f"{life['seed']}:{turn}")
        res = self.resolver.resolve(wkey, life["difficulty"], ch, out, rng)
        if res.died and res.death_cause is None:
            res.death_cause = "Bệnh nặng"

        async with self.db.transaction() as conn:
            cur = await conn.fetchrow("SELECT turns, status, current_seconds FROM lifetimes WHERE lifetime_id=$1 FOR UPDATE", lid)
            if cur["status"] != "active" or cur["turns"] != turn:
                raise SimulationError("Trạng thái nhân sinh đã thay đổi, hãy dùng /nhansinh tieptuc.")
            return await self._apply(conn, life, ch, out, res, rng, action, choice_index, free_text, causes, due_fate, provider)

    async def _npc_context(self, lid: str, ch: CharacterState) -> list[dict]:
        rows = await self.db.fetch(
            """SELECT n.npc_id, n.name, n.role, n.relation_to_player AS rel, n.born_seconds, n.realm_rank, COALESCE(r.affinity,0) AS aff
               FROM npcs n LEFT JOIN character_relations r ON r.npc_id=n.npc_id AND r.character_id=$2
               WHERE n.lifetime_id=$1 AND n.alive ORDER BY abs(COALESCE(r.affinity,0)) DESC LIMIT 8""", lid, ch.character_id)
        return [{"id": str(r["npc_id"]), "ten": r["name"], "vai_tro": r["role"], "quan_he": r["rel"], "than_thiet": r["aff"],
                 "tuoi": max(0, (ch.age_seconds - r["born_seconds"]) // YEAR_SECONDS), "canh_gioi_rank": r["realm_rank"]} for r in rows]

    async def _context(self, life, ch: CharacterState, npcs, causes, due_fate, action: str) -> dict:
        w = self.registry.get(life["world_key"])
        p, ad = w.profile, w.adapter
        mem = await self.memory.recall("character", ch.character_id, action, k=6)
        hist = [r["summary"] for r in await self.db.fetch(
            "SELECT summary FROM character_history WHERE character_id=$1 ORDER BY history_id DESC LIMIT 3", ch.character_id)][::-1]
        wev = [r["title"] for r in await self.db.fetch(
            "SELECT title FROM simulation_events WHERE lifetime_id=$1 AND scope IN ('world','faction') ORDER BY event_id DESC LIMIT 3", str(life["lifetime_id"]))]
        race = p.race(ch.race)
        return {
            "nhan_vat": {"ten": ch.name, "gioi_tinh": ch.gender, "chung_toc": race.name if race else ch.race, "than_phan": ch.identity, "tuoi": ch.age_years,
                         "tuoi_tho_toi_da": ch.lifespan_years, "canh_gioi": ad.format_realm(ch.realm_rank, ch.realm_stage), "tien_do": round(ch.progress, 1),
                         "nghe": ch.profession, "noi_o": ch.location, "chi_so": ch.stats, "tai_san": ad.format_wealth(ch.wealth),
                         "thien_phu": [t["name"] for t in ch.traits if t["kind"] in ("talent", "flaw", "linh_can", "element", "personality")],
                         "ky_nang": [f"{s['name']} ({s['grade_name']})" for s in ch.techniques][:10], "vat_pham": [i["name"] for i in ch.inventory][:12]},
            "thoi_gian": self.time.calendar(ch.age_seconds, life["era_start_year"]), "thoi_dai": life["era"], "do_kho": life["difficulty"],
            "npc": npcs, "ky_uc": mem, "lich_su_gan_day": hist, "bien_co_the_gioi_gan_day": wev,
            "nhan_qua_dao_han": [c["consequence"] for c in causes],
            "dinh_menh_chin_muoi": [t["description"] for t in due_fate],
            "mock": {"location": ch.location, "stat_keys": list(p.all_stats()), "has_power": bool(p.power_system), "progress": ch.progress,
                     "currency": p.base_currency.key, "npc_ids": [n["id"] for n in npcs]},
        }

    async def _apply(self, conn, life, ch: CharacterState, out: ValidatedOutcome, res: Resolution, rng: random.Random, action: str,
                     choice_index, free_text, causes, due_fate, provider: str) -> TurnResult:
        lid, cid, turn = str(life["lifetime_id"]), ch.character_id, life["turns"]
        wkey = life["world_key"]
        w = self.registry.get(wkey)
        p, adapter = w.profile, w.adapter
        t0 = life["current_seconds"]
        t1 = self.time.advance(t0, out.time_cost_seconds)
        notes: list[str] = list(res.notes)

        # chỉ số
        for k, d in out.stat_deltas.items():
            notes.append(f"{p.all_stats()[k]} {d:+d}")
        for k, d in res.stat_penalty.items():
            out.stat_deltas[k] = out.stat_deltas.get(k, 0) + d
        for k, d in out.stat_deltas.items():
            v = max(0, min(100, ch.stats.get(k, 40) + d))
            await conn.execute("INSERT INTO character_stats VALUES($1,$2,$3) ON CONFLICT (character_id, stat_key) DO UPDATE SET value=EXCLUDED.value", cid, k, v)
        # sức mạnh
        if p.power_system:
            await conn.execute("UPDATE character_cultivation SET realm_rank=$2, realm_stage=$3, progress=$4, breakthroughs = breakthroughs + $5 WHERE character_id=$1",
                               cid, res.new_rank, res.new_stage, res.new_progress, 1 if res.breakthrough == "success" else 0)
            if out.progress_delta and not res.breakthrough:
                notes.append(f"Tu vi +{out.progress_delta:g}")
        # tài sản
        wealth = dict(ch.wealth)
        for k, d in out.wealth_deltas.items():
            wealth[k] = max(0, wealth.get(k, 0) + d)
            notes.append(f"{p.currency(k).name} {d:+,}")
        wealth = {k: v for k, v in wealth.items() if v}
        upd_loc = out.location or ch.location
        await conn.execute("UPDATE characters SET wealth=$2, location=$3, profession=COALESCE($4, profession), lifespan_years=$5 WHERE character_id=$1",
                           cid, wealth, upd_loc, out.profession, res.lifespan_years)
        # vật phẩm
        for it in out.items_gained:
            row = await conn.fetchrow("SELECT item_uid FROM character_inventory WHERE character_id=$1 AND item_id=$2 AND status='owned' AND source<>'inherited' LIMIT 1", cid, it["item_id"])
            if row and it["grade"] < 3:
                await conn.execute("UPDATE character_inventory SET quantity = quantity + $2 WHERE item_uid=$1", row["item_uid"], it["quantity"])
            else:
                await conn.execute("INSERT INTO character_inventory(character_id, item_id, name, category, grade, quantity, source, meta, acquired_seconds) VALUES($1,$2,$3,$4,$5,$6,'found',$7,$8)",
                                   cid, it["item_id"], it["name"], it["category"], it["grade"], it["quantity"], {"description": it["description"]}, t1)
            notes.append(f"Nhận «{it['name']}» ×{it['quantity']}")
        for it in out.items_lost:
            rows = await conn.fetch("SELECT item_uid, quantity FROM character_inventory WHERE character_id=$1 AND item_id=$2 AND status='owned' ORDER BY quantity DESC", cid, it["item_id"])
            need = it["quantity"]
            for r in rows:
                take = min(need, r["quantity"])
                left = r["quantity"] - take
                await conn.execute("UPDATE character_inventory SET quantity=$2, status=CASE WHEN $2=0 THEN 'lost' ELSE status END WHERE item_uid=$1", r["item_uid"], left)
                need -= take
                if need <= 0:
                    break
            notes.append(f"Mất «{it['name']}»")
        for t in out.techniques:
            await conn.execute("""INSERT INTO character_skills(character_id, skill_key, name, kind, grade, grade_name, layers, payload) VALUES($1,$2,$3,$4,$5,$6,$7,$8)
                                  ON CONFLICT (character_id, skill_key) DO NOTHING""", cid, t["skill_key"], t["name"], t["kind"], t["grade"], t["grade_name"], t["layers"], {"description": t["description"]})
            notes.append(f"Lĩnh ngộ «{t['name']}» ({t['grade_name']})")
        # NPC & quan hệ
        for nc in out.npc_changes:
            await conn.execute("""INSERT INTO character_relations VALUES($1,$2,'quen biết',$3) ON CONFLICT (character_id, npc_id)
                                  DO UPDATE SET affinity = LEAST(100, GREATEST(-100, character_relations.affinity + $3))""", cid, nc["npc_id"], nc["affinity_delta"])
            if nc["note"]:
                await self.memory.remember("npc", nc["npc_id"], t1, nc["note"], importance=4, conn=conn)
        for n in out.new_npcs:
            race = ch.race
            span = int(adapter.lifespan_years(race, 0) * YEAR_SECONDS * rng.uniform(0.85, 1.15))
            nid = await conn.fetchval(
                """INSERT INTO npcs(lifetime_id, name, race, role, relation_to_player, personality, goals, location, born_seconds, lifespan_seconds)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) RETURNING npc_id""", lid, n["name"], race, n["role"], n["relation"], n["personality"], n["goals"],
                upd_loc, t1 - n["age_years"] * YEAR_SECONDS, span)
            await conn.execute("INSERT INTO character_relations VALUES($1,$2,$3,5)", cid, nid, n["relation"])
            await conn.execute("INSERT INTO npc_lifecycle(npc_id, last_tick_seconds) VALUES($1,$2)", nid, t1)
            notes.append(f"Quen biết {n['name']}")
        # nhân quả & định mệnh
        for ev in out.events:
            await self.causality.record(conn, lifetime_id=lid, turn=turn, game_seconds=t1, delay_seconds=ev["delay_seconds"], cause=ev["title"], consequence=ev["consequence"] or ev["title"])
            await conn.execute("INSERT INTO simulation_events(lifetime_id, game_seconds, scope, kind, title, payload) VALUES($1,$2,'personal',$3,$4,$5)", lid, t1, ev["kind"], ev["title"], ev)
        if causes:
            await self.causality.mark_manifested(conn, [c["cause_id"] for c in causes])
        for f in due_fate:
            await conn.execute("UPDATE fate_records SET status='triggered' WHERE lifetime_id=$1 AND thread_key=$2", lid, f["thread_key"])
            await conn.execute("INSERT INTO simulation_events(lifetime_id, game_seconds, scope, kind, title, payload) VALUES($1,$2,'personal','dinh_menh',$3,$4)", lid, t1, f["description"][:100], {})
        # thế giới & NPC vận hành độc lập
        world_notes = await self._tick_world(conn, lid, wkey, cid, t0, t1, rng)
        # lịch sử, ký ức
        await conn.execute("INSERT INTO character_history(character_id, turn, game_seconds, summary) VALUES($1,$2,$3,$4)", cid, turn + 1, t1, f"[{action[:60]}] {out.narrative[:220]}")
        await self.memory.remember("character", cid, t1, out.memory or out.narrative[:160], importance=5 if (res.breakthrough or out.techniques) else 3, conn=conn)
        await self.memory.compact("character", cid, conn=conn)
        # ghi nhận hành động (đề xuất gốc + kết quả kiểm duyệt)
        proposal = {"narrative": out.narrative, "choices": out.choices}
        await conn.execute("UPDATE simulation_choices SET chosen_index=$3, free_text=$4 WHERE lifetime_id=$1 AND turn=$2", lid, turn, choice_index, free_text)
        await conn.execute(
            """INSERT INTO simulation_actions(lifetime_id, turn, action_text, proposal, validation, outcome, time_cost_seconds, ai_provider)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8)""", lid, turn + 1, action, proposal,
            {"rejections": out.rejections, "lore_conflicts": out.lore_conflicts}, {"notes": notes, "resolution": asdict(res), "summary": out.summary()}, out.time_cost_seconds, provider)
        await conn.execute("INSERT INTO simulation_choices(lifetime_id, turn, narrative, options) VALUES($1,$2,$3,$4)", lid, turn + 1, out.narrative, out.choices)
        if (turn + 1) % 10 == 0:
            await conn.execute("INSERT INTO simulation_snapshots(lifetime_id, turn, state) VALUES($1,$2,$3) ON CONFLICT DO NOTHING", lid, turn + 1,
                               {"stats": ch.stats, "wealth": wealth, "realm": res.new_rank, "location": upd_loc})
        scene = {"narrative": out.narrative, "choices": out.choices}
        await conn.execute("UPDATE lifetimes SET current_seconds=$2, turns=turns+1, last_action_at=now(), state=$3 WHERE lifetime_id=$1", lid, t1, {"scene": scene, "notes": notes})
        await conn.execute("UPDATE player_profiles SET total_turns = total_turns + 1 WHERE user_id=$1", life["user_id"])

        final = None
        if res.died or res.ending_type == "Thành tiên" or res.ending_type == "Thành tựu đặc biệt":
            ending = res.ending_type or "Tử vong do biến cố"
            final = await self._finalize(conn, life, ch, ending, res.death_cause, t1, res.new_rank)
        return TurnResult(lid, turn + 1, out.narrative, out.choices, self.time.format_age(t1), self.time.calendar(t1, life["era_start_year"]),
                          self.time.format_duration(out.time_cost_seconds), notes, world_notes, final is not None, final, provider)

    async def _tick_world(self, conn, lid: str, wkey: str, cid: str, t0: int, t1: int, rng: random.Random) -> list[str]:
        p = self.registry.get(wkey).profile
        out_notes: list[str] = []
        facs = [dict(r) for r in await conn.fetch("SELECT faction_key, name, power FROM lifetime_factions WHERE lifetime_id=$1 AND alive", lid)]
        events = self.world_events.generate(p, facs, t0, t1, rng)
        for ev in events:
            await conn.execute("INSERT INTO simulation_events(lifetime_id, game_seconds, scope, kind, title, payload) VALUES($1,$2,$3,$4,$5,$6)",
                               lid, ev.game_seconds, "faction" if ev.faction_a else "world", ev.kind, ev.title, asdict(ev))
            for fk, pw in ev.power_delta.items():
                await conn.execute("UPDATE lifetime_factions SET power=$3, alive=($3>0) WHERE lifetime_id=$1 AND faction_key=$2", lid, fk, pw)
        out_notes += [e.title for e in events][:3]
        rows = await conn.fetch("SELECT * FROM npcs WHERE lifetime_id=$1 AND alive", lid)
        snaps = [NpcSnapshot(str(r["npc_id"]), r["name"], r["born_seconds"], r["lifespan_seconds"], True, r["realm_rank"], r["race"], r["faction_key"], r["location"]) for r in rows]
        alive_fac = [f["faction_key"] for f in facs if f["faction_key"] not in {k for e in events for k in e.destroyed}]
        for u in self.npc_brain.tick(wkey, snaps, t0, t1, rng, alive_fac):
            if u.died:
                await conn.execute("UPDATE npcs SET alive=false, died_seconds=$2, death_cause=$3 WHERE npc_id=$1", u.npc_id, u.died_seconds, u.died)
                rel = await conn.fetchrow("SELECT relation, affinity FROM character_relations WHERE character_id=$1 AND npc_id=$2", cid, u.npc_id)
                if rel and abs(rel["affinity"]) >= 30:
                    await self.memory.remember("character", cid, u.died_seconds or t1, u.notes[0], importance=8, tag="loss", conn=conn)
                    out_notes.append(u.notes[0])
            else:
                if u.realm_rank is not None:
                    await conn.execute("UPDATE npcs SET realm_rank=$2 WHERE npc_id=$1", u.npc_id, u.realm_rank)
                if u.location:
                    await conn.execute("UPDATE npcs SET location=$2 WHERE npc_id=$1", u.npc_id, u.location)
                if u.faction_key or u.clear_faction:
                    await conn.execute("UPDATE npcs SET faction_key=$2 WHERE npc_id=$1", u.npc_id, None if u.clear_faction else u.faction_key)
            for n in u.notes:
                await conn.execute("INSERT INTO npc_history(npc_id, game_seconds, summary) VALUES($1,$2,$3)", u.npc_id, t1, n)
            await conn.execute("UPDATE npc_lifecycle SET last_tick_seconds=$2 WHERE npc_id=$1", u.npc_id, t1)
        return out_notes

    # ═════════════════════════ KẾT THÚC NHÂN SINH ═════════════════════════
    async def end_lifetime(self, user_id: int) -> dict:
        life = await self.active_lifetime(user_id)
        if not life:
            raise SimulationError("Bạn không có nhân sinh nào đang diễn ra.")
        lid = str(life["lifetime_id"])
        try:
            async with self.cache.lock(f"life:{lid}", ttl=120, wait=2):
                async with self.db.transaction() as conn:
                    cur = await conn.fetchrow("SELECT status FROM lifetimes WHERE lifetime_id=$1 FOR UPDATE", lid)
                    if cur["status"] != "active":
                        raise SimulationError("Nhân sinh này đã kết thúc.")
                    ch = await self.load_state(lid, conn=conn)
                    return await self._finalize(conn, life, ch, "Thất bại", "Buông bỏ cuộc đời", life["current_seconds"], ch.realm_rank)
        except LockBusy:
            raise SimulationError("Nhân sinh đang được xử lý, vui lòng đợi.") from None

    async def _finalize(self, conn, life, ch: CharacterState, ending: str, cause: str | None, t_end: int, final_rank: int) -> dict:
        lid, cid, uid = str(life["lifetime_id"]), ch.character_id, life["user_id"]
        wkey = life["world_key"]
        p = self.registry.get(wkey).profile
        adapter = self.registry.get(wkey).adapter
        turns = life["turns"] + (1 if cause != "Buông bỏ cuộc đời" else 0)
        eligible = turns >= self.min_turns
        ex = await self.extractor.extract(conn, lifetime_id=lid, user_id=uid, character_id=cid, world_key=wkey, ending=ending, eligible=eligible)
        # thời gian thực có tương tác
        stamps = [r["created_at"] for r in await conn.fetch("SELECT created_at FROM simulation_actions WHERE lifetime_id=$1 ORDER BY turn", lid)]
        active = sum(min((b - a).total_seconds(), 600) for a, b in zip(stamps, stamps[1:])) / 60 + len(stamps) * 0.5
        diff = DIFFICULTIES[life["difficulty"]]
        age_y = t_end // YEAR_SECONDS
        n_tech = await conn.fetchval("SELECT count(*) FROM character_skills WHERE character_id=$1 AND payload->>'origin_asset_uid' IS NULL", cid)
        worlds_seen = await conn.fetchval("SELECT count(DISTINCT world_id) FROM lifetimes WHERE user_id=$1", uid)
        maxr = p.power_system.max_rank if p.power_system else 0
        got = eval_achievements(turns=turns, age_years=age_y, realm_rank=final_rank, max_rank=maxr, techniques=n_tech, distinct_worlds=worlds_seen, min_turns=self.min_turns)
        new_ach = []
        for k in got:
            if await conn.fetchval("INSERT INTO player_achievements(user_id, achievement_key, lifetime_id) VALUES($1,$2,$3) ON CONFLICT DO NOTHING RETURNING 1", uid, k, lid):
                new_ach.append(k)
        spent_today = await self.wallet.earned_since(uid, 24, "earn", "lifetime_reward")
        rr = compute_reward(RewardInput(life["cost"], turns, active, age_y, ch.lifespan_years, final_rank, maxr, len(got), diff.reward_mult),
                            min_turns=self.min_turns, daily_remaining=max(0, self.daily_cap - spent_today))
        reward = 0
        if rr.amount > 0:
            await self.wallet.credit(uid, rr.amount, idem_key=f"reward:lifetime:{lid}", reason="Thành tựu nhân sinh", ref_type="lifetime_reward", ref_id=lid, conn=conn)
            reward = rr.amount
        await conn.execute("INSERT INTO simulation_rewards(lifetime_id, amount, breakdown) VALUES($1,$2,$3) ON CONFLICT DO NOTHING", lid, reward,
                           {**rr.breakdown, "quality": rr.quality, "reason": rr.reason, "active_minutes": round(active, 1)})
        ach_reward = 0
        for k in new_ach:
            a = ACHIEVEMENTS[k]
            await self.wallet.credit(uid, a.reward, idem_key=f"ach:{uid}:{k}", reason=f"Thành tựu: {a.name}", ref_type="achievement", ref_id=k, conn=conn)
            ach_reward += a.reward
            if a.title:
                await conn.execute("INSERT INTO player_titles(user_id, title_key, name, source_lifetime_id) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING", uid, k, a.title, lid)
        summary = (f"{ch.name} ({adapter.format_realm(final_rank)}) kết thúc đời ở tuổi {age_y}: {cause or ending}. "
                   f"Trải qua {turns} lượt tại {p.name}.")
        status = "pending" if (eligible and ex.available > 0) else ("done" if eligible else "ineligible")
        await conn.execute("UPDATE lifetimes SET status='ended', ended_at=now(), ending_type=$2, ending_summary=$3, extraction_status=$4, current_seconds=$5 WHERE lifetime_id=$1",
                           lid, ending, summary, status, t_end)
        await conn.execute("UPDATE characters SET alive=false WHERE character_id=$1", cid)
        await conn.execute("UPDATE player_profiles SET lifetimes_completed = lifetimes_completed + 1 WHERE user_id=$1", uid)
        await conn.execute("INSERT INTO player_legacy(user_id, lifetime_id, summary, stats) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING", uid, lid, summary,
                           {"turns": turns, "age": age_y, "rank": final_rank, "world": wkey})
        await self.memory.remember("character", cid, t_end, summary, importance=9, tag="ending", conn=conn)
        return {"lifetime_id": lid, "ending": ending, "cause": cause, "summary": summary, "turns": turns, "age": age_y, "reward": reward,
                "reward_reason": rr.reason, "achievements": new_ach, "achievement_reward": ach_reward,
                "extraction": {"available": ex.available, "unrecoverable": ex.unrecoverable, "destroyed": ex.destroyed, "returned": ex.returned, "notes": ex.lines},
                "eligible": eligible}


def _stub_char(user_id: int) -> CharacterState:
    return CharacterState("0", "0", user_id, "?", stats={}, wealth={}, lifespan_years=10**6)
