"""Phần thưởng Linh Thạch cuối nhân sinh – chống farm: cần đủ lượt, thời gian thực & tiến triển; có trần/ngày."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RewardInput:
    cost_paid: int
    turns: int
    active_minutes: float  # tổng thời gian thực có tương tác (khe nghỉ > 10' không tính)
    age_years: int
    lifespan_years: int
    realm_rank: int
    max_rank: int
    achievements: int
    difficulty_reward_mult: float


@dataclass
class RewardResult:
    amount: int
    quality: float
    eligible: bool
    breakdown: dict = field(default_factory=dict)
    reason: str = ""


MAX_REFUND_RATIO = 0.6  # phần thưởng tối đa = 60% chi phí khởi tạo (nhân độ khó) → không thể "hoà vốn" bằng cách tua nhanh


def compute_reward(r: RewardInput, *, min_turns: int, daily_remaining: int, min_active_minutes: float = 5.0) -> RewardResult:
    if r.turns < min_turns:
        return RewardResult(0, 0.0, False, {}, f"Nhân sinh quá ngắn (<{min_turns} lượt) – chưa đủ thành tựu để lưu lại.")
    if r.active_minutes < min_active_minutes:
        return RewardResult(0, 0.0, False, {}, "Thời gian trải nghiệm thực tế quá ít.")
    parts = {
        "luot": 0.25 * min(r.turns / 80, 1.0),
        "thoi_gian": 0.15 * min(r.active_minutes / 60, 1.0),
        "tuoi_tho": 0.15 * min(r.age_years / max(min(r.lifespan_years, 90), 1), 1.0),
        "canh_gioi": 0.25 * (r.realm_rank / r.max_rank if r.max_rank else min(r.turns / 120, 1.0)),
        "thanh_tuu": 0.20 * min(r.achievements / 5, 1.0),
    }
    q = sum(parts.values())
    amount = int(r.cost_paid * MAX_REFUND_RATIO * q * r.difficulty_reward_mult)
    capped = max(0, min(amount, daily_remaining))
    note = "" if capped == amount else "Đã chạm trần thưởng 24 giờ."
    return RewardResult(capped, round(q, 3), True, {k: round(v, 3) for k, v in parts.items()}, note)
