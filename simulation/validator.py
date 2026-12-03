"""Kiểm duyệt đề xuất của AI: điều kiện, thời gian, tuổi, tài nguyên, vật phẩm, sức mạnh, nhất quán thế giới."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from character.models import STAT_MAX, STAT_MIN, CharacterState
from simulation.proposals import ValidatedOutcome
from simulation.time_engine import DAY, MONTH, YEAR, TimeEngine, TimeError
from worlds.shared.item_ids import slugify
from worlds.shared.world_registry import WorldRegistry

TECH_KINDS = ("cong_phap", "than_thong", "ky_nang", "tri_thuc")
DEFAULT_CHOICES = [
    {"text": "Tiếp tục con đường hiện tại", "hint": "Ổn định"},
    {"text": "Tìm hiểu xung quanh, tìm cơ hội mới", "hint": "Có thể gặp cơ duyên"},
    {"text": "Dành thời gian cho người thân và bằng hữu", "hint": "Củng cố quan hệ"},
]


@dataclass
class VContext:
    world_key: str
    character: CharacterState
    npc_ids: set[str]
    lifespan_seconds: int


def _s(v: Any, n: int) -> str:
    return str(v if v is not None else "").strip()[:n]


def _f(v: Any, default: float = 0.0) -> float:
    try:
        x = float(v)
        return x if x == x else default
    except (TypeError, ValueError):
        return default


def _i(v: Any, default: int = 0) -> int:
    return int(_f(v, default))


class ProposalValidator:
    def __init__(self, registry: WorldRegistry, time_engine: TimeEngine):
        self.registry, self.time = registry, time_engine

    def lore_conflicts(self, world_key: str, text: str) -> list[str]:
        low = text.lower()
        return sorted(t for t in self.registry.foreign_terms(world_key) if len(t) >= 6 and t.lower() in low)

    def validate(self, raw: dict, ctx: VContext) -> ValidatedOutcome:
        rw = self.registry.get(ctx.world_key)
        p, adapter, ch = rw.profile, rw.adapter, ctx.character
        out = ValidatedOutcome()
        rej = out.rejections

        out.narrative = _s(raw.get("narrative"), 2500) or "Thời gian lặng lẽ trôi qua."
        out.lore_conflicts = self.lore_conflicts(ctx.world_key, out.narrative)

        # ── thời gian
        tc = raw.get("time_cost") if isinstance(raw.get("time_cost"), dict) else {}
        try:
            secs = self.time.to_seconds(tc.get("amount", 1), tc.get("unit", "thang"))
        except TimeError as e:
            rej.append(f"Thời gian không hợp lệ ({e}); dùng mặc định 1 tháng.")
            secs = MONTH
        max_secs = int(p.rules.get("max_turn_years", 1) * YEAR)
        remaining = max(1, ctx.lifespan_seconds - ch.age_seconds)
        clamped = self.time.validate_cost(secs, max_seconds=max_secs, remaining_seconds=remaining + DAY)
        if clamped < secs:
            rej.append("Thời gian hành động bị cắt cho hợp lý.")
        out.time_cost_seconds = clamped
        months = clamped / MONTH

        out.risk = max(0.0, min(0.95, _f(raw.get("risk"))))
        out.death_cause = _s(raw.get("death_cause"), 120) or None

        # ── chỉ số
        names = p.all_stats()
        immutable = set(p.rules.get("immutable_stats", ()))
        positive = 0
        for sc in (raw.get("stat_changes") or [])[:6]:
            if not isinstance(sc, dict):
                continue
            k = slugify(_s(sc.get("stat"), 40))
            if k not in names:
                rej.append(f"Chỉ số lạ bị bỏ: {k}")
                continue
            if k in immutable:
                rej.append(f"Chỉ số {names[k]} là bẩm sinh, không thể thay đổi.")
                continue
            d = max(-5, min(5, _i(sc.get("delta"))))
            if d > 0:
                d = min(d, max(0, 8 - positive))
                positive += d
            cur = ch.stats.get(k, 40) + out.stat_deltas.get(k, 0)
            d = max(STAT_MIN - cur, min(STAT_MAX - cur, d))
            if d:
                out.stat_deltas[k] = out.stat_deltas.get(k, 0) + d

        # ── tiến triển sức mạnh (chỉ khi thế giới có hệ sức mạnh)
        ps = p.power_system
        if ps:
            cap = min(40.0, 5.0 + 10.0 * months)
            gain = max(0.0, min(_f(raw.get("progress_delta")), cap))
            diff = ps.realm_by_rank(ch.realm_rank).difficulty  # cảnh giới càng cao càng khó tích lũy
            out.progress_delta = round(gain * (0.5 + ch.stats.get("ngo_tinh", 50) / 100) * p.rules.get("progress_scale", 1.0) / diff ** 2, 1)
            if raw.get("breakthrough_attempt"):
                if ch.realm_rank >= ps.max_rank:
                    rej.append("Đã ở cảnh giới tối cao.")
                elif ch.progress + out.progress_delta < 100:
                    rej.append("Tích lũy chưa đủ để đột phá.")
                else:
                    out.breakthrough_attempt = True
        elif _f(raw.get("progress_delta")) or raw.get("breakthrough_attempt"):
            rej.append("Thế giới này không có hệ sức mạnh để tiến cảnh giới.")

        # ── tiền tệ
        income_cap = int(p.rules.get("income_cap_base", 5000) * (1 + 2 * ch.realm_rank) * max(1.0, months))
        gained_base = 0
        for wc in (raw.get("wealth_changes") or [])[:4]:
            if not isinstance(wc, dict):
                continue
            cur = p.currency(slugify(_s(wc.get("currency"), 40)))
            if cur is None or cur.kind == "resource":
                rej.append(f"Tiền tệ không thuộc thế giới này: {_s(wc.get('currency'), 30)}")
                continue
            d = _i(wc.get("delta"))
            have = ch.wealth.get(cur.key, 0) + out.wealth_deltas.get(cur.key, 0)
            if d > 0:
                room = max(0, income_cap - gained_base) // cur.value
                if d > room:
                    rej.append(f"Thu nhập {cur.name} vượt mức hợp lý, đã cắt.")
                    d = room
                gained_base += d * cur.value
            elif d < 0:
                d = max(d, -have)
            if d:
                out.wealth_deltas[cur.key] = out.wealth_deltas.get(cur.key, 0) + d

        # ── vật phẩm
        grade_cap = adapter.item_grade_cap(ch)
        top_grade = len(p.item_grades) - 1
        for it in (raw.get("items_gained") or [])[:4]:
            if not isinstance(it, dict) or not _s(it.get("name"), 80):
                continue
            name = _s(it.get("name"), 80)
            definition = p.item_def(slugify(name))
            cat = p.category(_s(it.get("category"), 60)) if not definition else p.category(definition.category)
            if cat is None:
                rej.append(f"Loại vật phẩm không tồn tại trong thế giới: {_s(it.get('category'), 30)}")
                continue
            grade = definition.grade if definition else max(0, min(top_grade, _i(it.get("grade"))))
            if grade > grade_cap:
                rej.append(f"Phẩm cấp của «{name}» quá cao so với cơ duyên hiện tại, đã hạ.")
                grade = grade_cap
            qty = 1 if grade >= 3 else max(1, min(20, _i(it.get("quantity"), 1)))
            local = definition.key if definition else ("gen_" + slugify(name))[:70]
            out.items_gained.append({"item_id": p.item_id(local), "name": definition.name if definition else name, "category": cat.key,
                                     "grade": grade, "quantity": qty, "description": _s(it.get("description"), 200)})
        owned = {slugify(i["name"]): i for i in ch.inventory}
        for it in (raw.get("items_lost") or [])[:4]:
            if not isinstance(it, dict):
                continue
            key = slugify(_s(it.get("name"), 80))
            have = owned.get(key)
            if not have:
                rej.append(f"Không sở hữu «{_s(it.get('name'), 30)}» để mất đi.")
                continue
            out.items_lost.append({"item_id": have["item_id"], "name": have["name"], "quantity": max(1, min(have["quantity"], _i(it.get("quantity"), 1)))})

        # ── công pháp / kỹ năng
        tcap = adapter.tech_grade_cap(ch)
        known = {t["skill_key"] for t in ch.techniques}
        for t in (raw.get("techniques_gained") or [])[:2]:
            if not isinstance(t, dict) or not _s(t.get("name"), 80):
                continue
            kind = _s(t.get("kind"), 20)
            if kind not in TECH_KINDS:
                kind = "ky_nang"
            if not ps and kind == "than_thong":
                rej.append("Thế giới phàm tục không có thần thông.")
                continue
            grade = max(0, min(len(p.tech_grades) - 1, _i(t.get("grade"))))
            if not ps:
                grade = min(grade, 1 if kind == "cong_phap" else 2)
            if grade > tcap and ps:
                rej.append(f"Phẩm cấp «{_s(t.get('name'), 40)}» vượt khả năng lĩnh ngộ, đã hạ.")
                grade = tcap
            local = ("gen_" + slugify(_s(t.get("name"), 80)))[:70]
            key = p.item_id(local)
            if key in known:
                continue
            out.techniques.append({"skill_key": key, "name": _s(t.get("name"), 80), "kind": kind, "grade": grade, "grade_name": p.tech_grades[grade],
                                   "layers": max(1, min(9, _i(t.get("layers"), 1))), "description": _s(t.get("description"), 200)})

        # ── NPC
        for nc in (raw.get("npc_changes") or [])[:6]:
            if not isinstance(nc, dict):
                continue
            nid = _s(nc.get("npc_id"), 60)
            if nid not in ctx.npc_ids:
                rej.append("NPC không tồn tại, bỏ qua thay đổi quan hệ.")
                continue
            out.npc_changes.append({"npc_id": nid, "affinity_delta": max(-30, min(30, _i(nc.get("affinity_delta")))), "note": _s(nc.get("note"), 150)})
        for n in (raw.get("new_npcs") or [])[:3]:
            if isinstance(n, dict) and _s(n.get("name"), 60):
                out.new_npcs.append({"name": _s(n.get("name"), 60), "role": _s(n.get("role"), 60), "relation": _s(n.get("relation"), 40) or "người quen",
                                     "age_years": max(0, min(300, _i(n.get("age"), 25))), "personality": [_s(n.get("personality"), 40)] if n.get("personality") else [],
                                     "goals": [_s(n.get("goal"), 60)] if n.get("goal") else []})

        # ── biến cố / nhân quả
        for ev in (raw.get("events") or [])[:3]:
            if not isinstance(ev, dict) or not _s(ev.get("title"), 100):
                continue
            dl = ev.get("delay") if isinstance(ev.get("delay"), dict) else {}
            try:
                delay = self.time.to_seconds(dl.get("amount", 1), dl.get("unit", "nam"))
            except TimeError:
                delay = YEAR
            out.events.append({"title": _s(ev.get("title"), 100), "kind": _s(ev.get("kind"), 30) or "nhan_qua",
                               "consequence": _s(ev.get("consequence"), 300), "delay_seconds": max(DAY, min(50 * YEAR, delay))})

        out.memory = _s(raw.get("memory"), 300)
        loc = _s(raw.get("location"), 80)
        out.location = loc or None
        prof = _s(raw.get("profession"), 60)
        if prof:
            pr = next((x for x in p.professions if x.key == slugify(prof) or slugify(x.name) == slugify(prof)), None)
            out.profession = pr.key if pr else None
            if not pr:
                rej.append(f"Nghề không thuộc thế giới này: {prof}")

        choices = []
        for c in (raw.get("choices") or [])[:5]:
            if isinstance(c, dict) and _s(c.get("text"), 140):
                choices.append({"text": _s(c.get("text"), 140), "hint": _s(c.get("hint"), 120)})
            elif isinstance(c, str) and c.strip():
                choices.append({"text": c.strip()[:140], "hint": ""})
        out.choices = choices if len(choices) >= 2 else (choices + DEFAULT_CHOICES)[:3]
        return out
