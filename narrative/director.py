"""Narrative Director: dựng prompt, gọi AI, trả về đề xuất thô (chưa được kiểm duyệt)."""
from __future__ import annotations

import json

from ai.base import AIRequest, Role
from ai.manager import APIManager
from ai.prompts import SYSTEM_CORE, TURN_SCHEMA, world_brief
from simulation.validator import ProposalValidator
from worlds.shared.world_registry import WorldRegistry


class NarrativeDirector:
    def __init__(self, ai: APIManager, registry: WorldRegistry, validator: ProposalValidator):
        self.ai, self.registry, self.validator = ai, registry, validator

    def _system(self, world_key: str, schema: str | None = None) -> str:
        p = self.registry.get(world_key).profile
        return f"{SYSTEM_CORE}\n\n{world_brief(p)}\n\nSCHEMA JSON:\n{schema or TURN_SCHEMA}"

    async def opening(self, world_key: str, brief: dict, seed: int) -> dict:
        user = ("Hãy viết đoạn MỞ ĐẦU cho một nhân sinh mới, và 3 lựa chọn đầu tiên. Chỉ cần các khoá: narrative, choices, memory.\n"
                + json.dumps(brief, ensure_ascii=False))
        meta = {"kind": "opening", "seed": seed, **{k: brief.get(k) for k in ("location", "identity", "race", "family")}}
        raw, resp = await self.ai.complete_json(AIRequest(Role.NARRATIVE_DIRECTOR, self._system(world_key), user, meta=meta, max_tokens=900))
        return raw

    async def propose_turn(self, world_key: str, ctx: dict, action: str, seed: int) -> tuple[dict, str]:
        user = ("NGỮ CẢNH HIỆN TẠI:\n" + json.dumps(ctx, ensure_ascii=False) + f"\n\nHÀNH ĐỘNG CỦA NGƯỜI CHƠI: {action}\n"
                "Hãy mô phỏng kết quả hành động này và đề xuất JSON theo schema. Nếu có 'nhan_qua_dao_han' hoặc 'dinh_menh_chin_muoi' hãy lồng chúng vào diễn biến.")
        meta = {"kind": "turn", "seed": seed, "action": action, **ctx.get("mock", {})}
        system = self._system(world_key)
        req = AIRequest(Role.NARRATIVE_DIRECTOR, system, user, meta=meta)
        raw, resp = await self.ai.complete_json(req)
        conflicts = self.validator.lore_conflicts(world_key, str(raw.get("narrative", "")))
        if conflicts:  # Lore Validator: yêu cầu viết lại 1 lần
            req2 = AIRequest(Role.LORE_VALIDATOR, system, user + f"\n\nCẢNH BÁO: lần trước bạn dùng thuật ngữ của thế giới khác ({', '.join(conflicts)}). Viết lại, chỉ dùng thuật ngữ của thế giới hiện tại.",
                             meta=meta)
            try:
                raw, resp = await self.ai.complete_json(req2)
            except Exception:
                pass  # giữ bản cũ; validator sẽ ghi cảnh báo
        return raw, resp.provider
