"""Provider giả lập offline (dev/test hoặc khi chưa có API key). Sinh JSON hợp lệ theo schema, tất định theo seed."""
from __future__ import annotations

import json
import random

from ai.base import AIRequest, AIResponse, Provider

_SCENES = [
    "Ngày tháng trôi qua lặng lẽ, bạn dần quen với nhịp sống nơi {loc}. Những gương mặt quen thuộc vẫn ở đó, nhưng mỗi người đều mang một tâm sự riêng.",
    "Một biến động nhỏ xảy ra ở {loc} khiến mọi người xôn xao. Bạn đứng giữa dòng chảy ấy, lắng nghe, quan sát và cân nhắc bước đi kế tiếp.",
    "Công sức bền bỉ của bạn bắt đầu cho thấy kết quả. Dẫu chưa thể gọi là thành tựu, nhưng từng bước chân đều để lại dấu vết trên con đường phía trước.",
    "Gió đổi chiều. Ở {loc}, tin đồn về một cơ hội hiếm có lan truyền, kéo theo cả hy vọng lẫn ganh đua giữa những người xung quanh.",
]
_CHOICES = [
    ("Chuyên tâm rèn luyện, tích lũy nền tảng", "An toàn, tiến bộ chậm mà chắc"),
    ("Tìm hiểu tin đồn và dò la cơ hội", "Có thể gặp cơ duyên hoặc rắc rối"),
    ("Kết giao, củng cố quan hệ với người quanh mình", "Tăng quan hệ, tốn thời gian"),
    ("Mạo hiểm tới nơi nguy hiểm để tìm cơ duyên", "Rủi ro cao, phần thưởng lớn"),
    ("Làm việc kiếm tài nguyên để đảm bảo cuộc sống", "Ổn định, tăng của cải"),
]


class MockProvider(Provider):
    name = "mock"

    async def complete(self, req: AIRequest, *, api_key: str, model: str, timeout: float) -> AIResponse:
        m = req.meta or {}
        kind = m.get("kind", "turn")
        if kind == "ping":
            text = '{"ok": true}'
        else:
            rng = random.Random(m.get("seed", 0))
            text = json.dumps(self._opening(rng, m) if kind == "opening" else self._turn(rng, m), ensure_ascii=False)
        return AIResponse(text, self.name, model, len(req.user) // 4, len(text) // 4, 1)

    def _choices(self, rng: random.Random, n: int) -> list[dict]:
        return [{"text": t, "hint": h} for t, h in rng.sample(_CHOICES, n)]

    def _opening(self, rng: random.Random, m: dict) -> dict:
        return {
            "narrative": (f"Bạn mở mắt chào đời tại {m.get('location', 'một nơi xa lạ')}, trong thân phận {m.get('identity', 'người bình thường')}"
                          f" thuộc {m.get('race', 'nhân tộc')}. {m.get('family', '')} Thiên mệnh đã được an bài, nhưng con đường phía trước vẫn do bạn tự bước."),
            "choices": self._choices(rng, 3), "memory": "Khởi đầu một đời mới.",
        }

    def _turn(self, rng: random.Random, m: dict) -> dict:
        action = (m.get("action") or "").strip()
        scene = rng.choice(_SCENES).format(loc=m.get("location") or "nơi này")
        if action:
            scene = f"Bạn quyết định: «{action}». " + scene
        out = {
            "narrative": scene,
            "time_cost": {"amount": rng.choice([1, 2, 3, 6]), "unit": "thang"},
            "risk": round(rng.uniform(0.3, 0.5), 2) if rng.random() < 0.06 else round(rng.random() * 0.12, 2),
            "death_cause": None,
            "stat_changes": [{"stat": rng.choice(m.get("stat_keys") or ["ngo_tinh"]), "delta": rng.choice([-1, 1, 1, 2]), "reason": "trải nghiệm"}],
            "progress_delta": rng.randint(3, 14) if m.get("has_power") else 0,
            "breakthrough_attempt": False,
            "wealth_changes": [],
            "items_gained": [], "items_lost": [], "techniques_gained": [], "npc_changes": [], "new_npcs": [], "events": [],
            "memory": scene[:120],
            "choices": self._choices(rng, rng.choice([3, 4])),
        }
        if m.get("currency") and rng.random() < 0.4:
            out["wealth_changes"].append({"currency": m["currency"], "delta": rng.randint(5, 80), "reason": "công việc"})
        if m.get("npc_ids") and rng.random() < 0.5:
            out["npc_changes"].append({"npc_id": rng.choice(m["npc_ids"]), "affinity_delta": rng.choice([-3, 2, 4]), "note": "gặp gỡ"})
        if m.get("has_power") and (m.get("progress", 0) >= 100) and rng.random() < 0.7:
            out["breakthrough_attempt"] = True
        return out
