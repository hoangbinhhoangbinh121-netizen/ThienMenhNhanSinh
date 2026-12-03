"""Resolver: mọi yếu tố ngẫu nhiên (đột phá, nguy hiểm, tử vong tự nhiên) do ENGINE tung xúc xắc – không phải AI."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from character.models import YEAR_SECONDS, CharacterState
from economy.pricing import DIFFICULTIES
from simulation.proposals import ValidatedOutcome
from worlds.shared.common import ENDING_RETENTION
from worlds.shared.world_registry import WorldRegistry

CAUSE_TO_ENDING = {"Hết tuổi thọ": "Thọ chung", "Bệnh nặng": "Bệnh tật", "Tai nạn": "Tai nạn", "Chết trong chiến tranh": "Chiến tranh",
                   "Bị sát hại": "Tử vong do biến cố", "Thiên tai": "Tử vong do biến cố"}


@dataclass
class Resolution:
    new_rank: int
    new_progress: float
    new_stage: int
    breakthrough: str | None = None  # "success" | "fail"
    died: bool = False
    death_cause: str | None = None
    ending_type: str | None = None
    lifespan_years: int = 0
    notes: list[str] = field(default_factory=list)
    stat_penalty: dict[str, int] = field(default_factory=dict)


class Resolver:
    def __init__(self, registry: WorldRegistry):
        self.registry = registry

    def resolve(self, world_key: str, difficulty: str, ch: CharacterState, out: ValidatedOutcome, rng: random.Random) -> Resolution:
        rw = self.registry.get(world_key)
        p, adapter, diff = rw.profile, rw.adapter, DIFFICULTIES[difficulty]
        ps = p.power_system
        rank = ch.realm_rank
        progress = min(100.0, ch.progress + out.progress_delta) if ps else 0.0
        res = Resolution(rank, progress, ch.realm_stage, lifespan_years=ch.lifespan_years)

        # ── đột phá
        if out.breakthrough_attempt and ps:
            proj = type(ch)(**{**ch.__dict__, "progress": progress})
            if rng.random() < adapter.breakthrough_chance(proj):
                res.new_rank, res.new_progress, res.breakthrough = rank + 1, 0.0, "success"
                res.lifespan_years = max(ch.lifespan_years, adapter.lifespan_years(ch.race, res.new_rank))
                res.notes.append(f"Đột phá thành công: {adapter.format_realm(res.new_rank, 1)}")
                if res.new_rank >= ps.max_rank:
                    res.ending_type = "Thành tiên" if "Thành tiên" in p.ending_types else "Thành tựu đặc biệt"
            else:
                res.breakthrough, res.new_progress = "fail", max(60.0, progress - 30)
                res.stat_penalty = {"tam_canh": -2}
                res.notes.append("Đột phá thất bại, căn cơ tổn hại.")
                if rng.random() < 0.02 * diff.risk_mult * (1 + rank * 0.15):
                    return self._die(res, p, rng, "Tẩu hỏa nhập ma" if "Tẩu hỏa nhập ma" in p.death_conditions else "Thiên kiếp" if "Thiên kiếp" in p.death_conditions else "Bệnh nặng")
        if ps:
            minor = ps.realm_by_rank(res.new_rank).minor_stages
            res.new_stage = max(1, min(minor, 1 + int(res.new_progress / (100 / max(minor, 1)))))
            if res.new_progress >= 100:
                res.new_stage = minor

        # ── nguy hiểm của hành động
        # chỉ hành động thực sự nguy hiểm (risk > 0.15) mới có xác suất tử vong; tuổi già xử lý riêng bên dưới
        if out.risk > 0.15 and rng.random() < min(0.5, (out.risk - 0.1) * diff.risk_mult * 0.6):
            causes = [c for c in p.death_conditions if c != "Hết tuổi thọ"]
            return self._die(res, p, rng, out.death_cause or rng.choice(causes))

        # ── tuổi thọ / tử vong tự nhiên
        age_after = ch.age_seconds + out.time_cost_seconds
        age_y = age_after // YEAR_SECONDS
        if age_y >= res.lifespan_years:
            return self._die(res, p, rng, "Hết tuổi thọ")
        years = out.time_cost_seconds / YEAR_SECONDS
        h = adapter.baseline_hazard(int(age_y), res.lifespan_years)
        if years > 0 and rng.random() < 1 - (1 - min(h, 0.95)) ** years:
            return self._die(res, p, rng, rng.choice(["Bệnh nặng", "Tai nạn"]))
        return res

    def _die(self, res: Resolution, p, rng, cause: str) -> Resolution:
        res.died, res.death_cause = True, cause
        res.ending_type = CAUSE_TO_ENDING.get(cause, "Tử vong do biến cố")
        res.notes.append(f"Tử vong: {cause}")
        return res


def retention_for(ending: str) -> float:
    return ENDING_RETENTION.get(ending, 0.6)
