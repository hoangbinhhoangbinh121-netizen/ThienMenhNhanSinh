import random
import unittest

from character.generator import CharacterGenerator
from character.models import CharacterState, YEAR_SECONDS
from economy.currency import format_linh_thach, parse_amount, to_base
from economy.pricing import DIFFICULTIES, PricingService
from economy.rewards import RewardInput, compute_reward
from npc.brain import NPCBrain, NpcSnapshot
from simulation.resolver import Resolver
from simulation.proposals import ValidatedOutcome
from simulation.time_engine import DAY, MONTH, YEAR, TimeEngine, TimeError
from simulation.validator import ProposalValidator, VContext
from worlds.shared.compatibility import AssetDescriptor, CompatibilityEngine, Level
from worlds.shared.item_ids import make_item_id, parse_item_id, slugify
from worlds.shared.world_registry import WorldRegistry, WorldProfileError, validate_profile

REG = WorldRegistry().discover()


def mkchar(world="cultivation", **kw):
    p = REG.get(world).profile
    base = dict(character_id="c", lifetime_id="l", user_id=1, name="T", race=p.races[0].key, stats={k: 50 for k in p.all_stats()}, wealth={}, lifespan_years=100)
    base.update(kw)
    return CharacterState(**base)


class CurrencyTests(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(to_base(1, 1), 100)
        self.assertEqual(to_base(1, 2), 10_000)
        self.assertEqual(to_base(1, 3), 1_000_000)

    def test_parse_and_format(self):
        self.assertEqual(parse_amount("500"), 500)
        self.assertEqual(parse_amount("5 trung"), 500)
        self.assertEqual(parse_amount("2cp"), 2_000_000)
        self.assertIn("Trung phẩm", format_linh_thach(12_345))
        with self.assertRaises(ValueError):
            parse_amount("abc")

    def test_default_costs_match_spec(self):
        pr = PricingService(REG)
        spec = {"mortal": 100, "wuxia": 300, "cultivation": 500, "magic": 700, "fantasy": 800, "apocalypse": 1000, "primordial": 1500, "mythology": 1800, "multiverse": 2000}
        for k, v in spec.items():
            self.assertEqual(pr.base_cost(k), v)
            self.assertEqual(pr.cost(k, "thuong"), v)
        pr.set_override("mortal", 250)
        self.assertEqual(pr.cost("mortal", "thuong"), 250)
        self.assertGreater(pr.cost("mortal", "de"), pr.cost("mortal", "kho"))


class ItemIdTests(unittest.TestCase):
    def test_namespacing_prevents_collisions(self):
        self.assertNotEqual(make_item_id("cultivation", "sword_001"), make_item_id("wuxia", "sword_001"))
        self.assertEqual(parse_item_id("fantasy:sword_001"), ("fantasy", "sword_001"))
        with self.assertRaises(ValueError):
            parse_item_id("sword_001")
        self.assertEqual(slugify("Hạ phẩm Linh Thạch"), "ha_pham_linh_thach")


class TimeTests(unittest.TestCase):
    def test_units_and_limits(self):
        t = TimeEngine()
        self.assertEqual(t.to_seconds(3, "tháng"), 3 * MONTH)
        self.assertEqual(t.to_seconds(1, "thập kỷ"), 10 * YEAR)
        with self.assertRaises(TimeError):
            t.to_seconds(0, "nam")
        with self.assertRaises(TimeError):
            t.to_seconds(1, "tuan")
        self.assertEqual(t.validate_cost(50 * YEAR, max_seconds=2 * YEAR), 2 * YEAR)
        self.assertEqual(t.validate_cost(5 * YEAR, max_seconds=10 * YEAR, remaining_seconds=YEAR), YEAR)
        with self.assertRaises(TimeError):
            t.advance(100, -1)
        self.assertEqual(t.format_age(7 * YEAR + 2 * MONTH), "7 tuổi 2 tháng")


class RegistryTests(unittest.TestCase):
    def test_nine_worlds_valid(self):
        self.assertEqual(len(REG.all()), 9)
        for w in REG.all():
            self.assertEqual(validate_profile(w.profile), [], w.profile.key)

    def test_each_world_has_own_systems(self):
        self.assertIsNone(REG.get("mortal").profile.power_system)
        names = {w.profile.key: [r.name for r in w.profile.power_system.realms] for w in REG.all() if w.profile.power_system}
        self.assertEqual(len(names["cultivation"]), 16)
        self.assertEqual(names["magic"][0], "Học Đồ")
        self.assertEqual(names["wuxia"][-1], "Võ Đạo Chí Tôn")
        # Linh Thạch chỉ là tiền tệ của Tu Tiên Giới; thế giới khác dùng tiền riêng
        for k in ("wuxia", "magic", "apocalypse", "mortal"):
            self.assertFalse(any("Linh Thạch" in c.name for c in REG.get(k).profile.currencies))
        self.assertTrue(any("Ma tinh" in c.name for c in REG.get("magic").profile.currencies))
        self.assertTrue(any("Tinh hạch" in c.name for c in REG.get("apocalypse").profile.currencies))

    def test_duplicate_registration_rejected(self):
        r = WorldRegistry()
        r.register(REG.get("mortal").profile)
        with self.assertRaises(WorldProfileError):
            r.register(REG.get("mortal").profile)

    def test_foreign_terms(self):
        self.assertIn("Kim Đan", REG.get("mortal").profile.vocabulary() | REG.foreign_terms("mortal"))
        self.assertNotIn("Kim Đan", REG.foreign_terms("cultivation"))


class CompatTests(unittest.TestCase):
    def setUp(self):
        self.c = CompatibilityEngine()

    def asset(self, **kw):
        d = dict(kind="technique", key="cultivation:x", name="X", world_key="cultivation", family="qi", grade=8, max_grade=8)
        d.update(kw)
        return AssetDescriptor(**d)

    def test_same_world_full(self):
        self.assertEqual(self.c.evaluate(self.asset(), REG.get("cultivation").profile).level, Level.FULL)

    def test_emperor_grade_never_becomes_power_in_mortal_world(self):
        r = self.c.evaluate(self.asset(), REG.get("mortal").profile)
        self.assertLessEqual(r.level, Level.KNOWLEDGE_ONLY)
        self.assertFalse(r.usable)

    def test_qi_to_mana_is_not_auto_converted(self):
        r = self.c.evaluate(self.asset(), REG.get("magic").profile)
        self.assertEqual(r.level, Level.KNOWLEDGE_ONLY)

    def test_partial_and_cap(self):
        r = self.c.evaluate(self.asset(), REG.get("primordial").profile)
        self.assertEqual(r.level, Level.PARTIAL)
        self.assertLessEqual(r.power_ratio, 0.35)

    def test_blocked_cases(self):
        t = REG.get("magic").profile
        self.assertEqual(self.c.evaluate(self.asset(cross_world=False), t).level, Level.NONE)
        self.assertEqual(self.c.evaluate(self.asset(kind="item", is_currency=True), t).level, Level.NONE)

    def test_physique_into_mortal_is_memory_only(self):
        r = self.c.evaluate(self.asset(kind="physique", grade=3, max_grade=8), REG.get("mortal").profile)
        self.assertEqual(r.level, Level.MEMORY_ONLY)

    def test_mundane_assets_travel_fine(self):
        r = self.c.evaluate(self.asset(kind="skill", family="mundane", grade=0, world_key="mortal"), REG.get("magic").profile)
        self.assertEqual(r.level, Level.FULL)


class GeneratorTests(unittest.TestCase):
    def test_deterministic_and_all_worlds(self):
        g = CharacterGenerator(REG)
        for k in REG.keys():
            a, b = g.roll(k, "thuong", seed=7), g.roll(k, "thuong", seed=7)
            self.assertEqual(a.character, b.character)
            self.assertTrue(a.npcs and a.factions and a.fate)
            self.assertTrue(all(i["item_id"].startswith(k + ":") for i in a.inventory))
        c = g.roll("cultivation", "thuong", seed=1).character
        self.assertIn("linh_can", c["stats"])
        m = g.roll("mortal", "thuong", seed=1).character
        self.assertNotIn("linh_can", m["stats"])


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.v = ProposalValidator(REG, TimeEngine())

    def ctx(self, world="cultivation", **kw):
        ch = mkchar(world, **kw)
        return VContext(world, ch, {"npc1"}, ch.lifespan_years * YEAR)

    def test_foreign_currency_and_category_rejected(self):
        out = self.v.validate({"narrative": "x", "wealth_changes": [{"currency": "dong_vang", "delta": 5}],
                               "items_gained": [{"name": "Ma trượng", "category": "Ma trượng", "grade": 0}]}, self.ctx())
        self.assertEqual(out.wealth_deltas, {})
        self.assertEqual(out.items_gained, [])
        self.assertTrue(out.rejections)

    def test_item_grade_capped_and_namespaced(self):
        out = self.v.validate({"narrative": "x", "items_gained": [{"name": "Thần kiếm", "category": "Thần khí", "grade": 6}]}, self.ctx())
        self.assertEqual(len(out.items_gained), 1)
        it = out.items_gained[0]
        self.assertTrue(it["item_id"].startswith("cultivation:"))
        self.assertLessEqual(it["grade"], REG.get("cultivation").adapter.item_grade_cap(mkchar()))

    def test_immutable_and_unknown_stats(self):
        out = self.v.validate({"narrative": "x", "stat_changes": [{"stat": "linh_can", "delta": 5}, {"stat": "ma_luc", "delta": 5}, {"stat": "ngo_tinh", "delta": 99}]}, self.ctx())
        self.assertEqual(out.stat_deltas, {"ngo_tinh": 5})

    def test_time_clamped_and_unit_checked(self):
        out = self.v.validate({"narrative": "x", "time_cost": {"amount": 500, "unit": "nam"}}, self.ctx("mortal"))
        self.assertLessEqual(out.time_cost_seconds, 2 * YEAR)
        out = self.v.validate({"narrative": "x", "time_cost": {"amount": 3, "unit": "banana"}}, self.ctx())
        self.assertEqual(out.time_cost_seconds, MONTH)

    def test_no_power_progress_in_mortal_world(self):
        out = self.v.validate({"narrative": "x", "progress_delta": 30, "breakthrough_attempt": True}, self.ctx("mortal"))
        self.assertEqual(out.progress_delta, 0)
        self.assertFalse(out.breakthrough_attempt)

    def test_breakthrough_needs_progress(self):
        out = self.v.validate({"narrative": "x", "breakthrough_attempt": True}, self.ctx(progress=10.0))
        self.assertFalse(out.breakthrough_attempt)
        out = self.v.validate({"narrative": "x", "breakthrough_attempt": True}, self.ctx(progress=100.0))
        self.assertTrue(out.breakthrough_attempt)

    def test_unknown_npc_ignored_and_wealth_cannot_go_negative(self):
        p = REG.get("mortal").profile
        out = self.v.validate({"narrative": "x", "npc_changes": [{"npc_id": "ghost", "affinity_delta": 20}, {"npc_id": "npc1", "affinity_delta": 99}],
                               "wealth_changes": [{"currency": "dong_tien", "delta": -500}]}, self.ctx("mortal", wealth={"dong_tien": 30}))
        self.assertEqual([n["npc_id"] for n in out.npc_changes], ["npc1"])
        self.assertEqual(out.npc_changes[0]["affinity_delta"], 30)
        self.assertEqual(out.wealth_deltas, {"dong_tien": -30})

    def test_lore_conflict_detected(self):
        self.assertTrue(self.v.lore_conflicts("mortal", "Hắn đã đột phá lên Kim Đan"))
        self.assertFalse(self.v.lore_conflicts("cultivation", "Hắn đã đột phá lên Kim Đan"))

    def test_choices_defaulted(self):
        self.assertGreaterEqual(len(self.v.validate({"narrative": "x"}, self.ctx()).choices), 2)


class ResolverTests(unittest.TestCase):
    def test_deterministic_and_old_age_death(self):
        r = Resolver(REG)
        ch = mkchar("mortal", lifespan_years=60, age_seconds=59 * YEAR + 6 * MONTH)
        out = ValidatedOutcome(time_cost_seconds=2 * YEAR)
        a = r.resolve("mortal", "thuong", ch, out, random.Random(1))
        self.assertTrue(a.died)
        self.assertEqual(a.ending_type, "Thọ chung")

    def test_breakthrough_rolls_by_engine(self):
        r = Resolver(REG)
        ch = mkchar(progress=100.0, stats={k: 95 for k in REG.get("cultivation").profile.all_stats()})
        out = ValidatedOutcome(time_cost_seconds=MONTH, breakthrough_attempt=True)
        res = [r.resolve("cultivation", "thuong", ch, out, random.Random(i)) for i in range(40)]
        wins = sum(1 for x in res if x.breakthrough == "success")
        self.assertTrue(0 < wins < 40)
        self.assertTrue(all(x.new_rank == 1 for x in res if x.breakthrough == "success"))
        again = r.resolve("cultivation", "thuong", ch, out, random.Random(5))
        self.assertEqual(again.breakthrough, res[5].breakthrough)


class NpcTests(unittest.TestCase):
    def test_aging_and_determinism(self):
        b = NPCBrain(REG)
        old = NpcSnapshot("a", "Cụ", 0, 60 * YEAR, True, 0, "con_nguoi", None, "x")
        young = NpcSnapshot("b", "Trẻ", 50 * YEAR, 80 * YEAR, True, 0, "con_nguoi", None, "x")
        r1 = b.tick("mortal", [old, young], 59 * YEAR, 62 * YEAR, random.Random(3), ["f1"])
        r2 = b.tick("mortal", [old, young], 59 * YEAR, 62 * YEAR, random.Random(3), ["f1"])
        self.assertEqual([(u.npc_id, u.died) for u in r1], [(u.npc_id, u.died) for u in r2])
        self.assertEqual(next(u for u in r1 if u.npc_id == "a").died, "Hết tuổi thọ")


class RewardTests(unittest.TestCase):
    base = dict(cost_paid=500, turns=80, active_minutes=60, age_years=70, lifespan_years=100, realm_rank=8, max_rank=15, achievements=5, difficulty_reward_mult=1.0)

    def test_anti_farm(self):
        short = compute_reward(RewardInput(**{**self.base, "turns": 3}), min_turns=10, daily_remaining=10_000)
        self.assertEqual(short.amount, 0)
        fast = compute_reward(RewardInput(**{**self.base, "active_minutes": 1}), min_turns=10, daily_remaining=10_000)
        self.assertEqual(fast.amount, 0)

    def test_reward_never_exceeds_cost_fraction_or_daily_cap(self):
        full = compute_reward(RewardInput(**{**self.base, "realm_rank": 15}), min_turns=10, daily_remaining=10_000)
        self.assertLessEqual(full.amount, int(500 * 0.6))
        capped = compute_reward(RewardInput(**self.base), min_turns=10, daily_remaining=7)
        self.assertEqual(capped.amount, 7)


if __name__ == "__main__":
    unittest.main()
