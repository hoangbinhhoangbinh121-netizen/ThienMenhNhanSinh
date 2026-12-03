"""Prompt có phiên bản (đồng bộ vào bảng ai_prompt_versions)."""
from __future__ import annotations

PROMPT_VERSION = 1

SYSTEM_CORE = """Bạn là hệ thống mô phỏng nhân sinh "Thiên Mệnh Nhân Sinh". Bạn đóng các vai: Narrative Director (dẫn truyện), NPC Brain, Fate Weaver, Event Generator, Lore Validator.
QUY TẮC TUYỆT ĐỐI:
1. Bạn chỉ ĐỀ XUẤT kết quả dưới dạng JSON. Hệ thống sẽ kiểm tra và có thể từ chối/cắt bớt đề xuất của bạn.
2. Chỉ dùng thuật ngữ, cảnh giới, tiền tệ, vật phẩm, nghề nghiệp của ĐÚNG thế giới hiện tại (liệt kê bên dưới). Không du nhập hệ thống của thế giới khác.
3. Hành động tốn thời gian hợp lý. Không để nhân vật đạt thành tựu phi thực tế trong thời gian ngắn.
4. Tiếng Việt, văn phong dẫn truyện cuốn hút, 80-220 từ cho "narrative".
5. Đưa ra 2-5 lựa chọn khác nhau về hướng đi (không lặp ý).
6. Trả về MỘT object JSON duy nhất, không kèm giải thích."""

TURN_SCHEMA = """{
 "narrative": "đoạn dẫn truyện kết quả hành động",
 "time_cost": {"amount": số>0, "unit": "giay|phut|gio|ngay|thang|nam"},
 "risk": 0.0-1.0 (độ nguy hiểm thực sự của hành động),
 "death_cause": null hoặc "nguyên nhân nếu thất bại chí mạng",
 "stat_changes": [{"stat": "khoá chỉ số", "delta": số nguyên nhỏ, "reason": "..."}],
 "progress_delta": số (tiến độ tu luyện/phát triển sức mạnh, 0-30),
 "breakthrough_attempt": true|false,
 "wealth_changes": [{"currency": "khoá tiền tệ", "delta": số nguyên, "reason": "..."}],
 "items_gained": [{"name": "...", "category": "...", "grade": số, "quantity": số, "description": "..."}],
 "items_lost": [{"name": "...", "quantity": số}],
 "techniques_gained": [{"name": "...", "kind": "cong_phap|than_thong|ky_nang|tri_thuc", "grade": số, "layers": số, "description": "..."}],
 "npc_changes": [{"npc_id": "id", "affinity_delta": số, "note": "..."}],
 "new_npcs": [{"name": "...", "role": "...", "relation": "...", "age": số, "personality": "...", "goal": "..."}],
 "events": [{"title": "...", "kind": "...", "consequence": "hậu quả tương lai", "delay": {"amount": số, "unit": "..."}}],
 "memory": "một câu ghi nhớ quan trọng",
 "location": "nơi ở mới nếu đổi",
 "profession": "nghề mới nếu đổi (khoá nghề hợp lệ)",
 "choices": [{"text": "...", "hint": "gợi ý rủi ro/lợi ích"}]
}"""

PROMPTS = {
    "system_core": (PROMPT_VERSION, SYSTEM_CORE),
    "turn_schema": (PROMPT_VERSION, TURN_SCHEMA),
}


def world_brief(p) -> str:
    realms = " → ".join(r.name for r in p.power_system.realms) if p.power_system else "(không có hệ sức mạnh)"
    cur = ", ".join(f"{c.name}[{c.key}]" for c in p.currencies)
    cats = ", ".join(c.name for c in p.item_categories)
    prof = ", ".join(f"{x.name}[{x.key}]" for x in p.professions)
    stats = ", ".join(f"{k}={v}" for k, v in p.all_stats().items())
    return (f"THẾ GIỚI: {p.name} ({p.han_name}) – {p.tagline}\nHệ sức mạnh: {realms}\nTiền tệ: {cur}\n"
            f"Loại vật phẩm: {cats}\nPhẩm cấp vật phẩm: {', '.join(p.item_grades)}\nPhẩm cấp công pháp/kỹ năng: {', '.join(p.tech_grades)}\n"
            f"Nghề nghiệp: {prof}\nChỉ số hợp lệ: {stats}\nChiến đấu: {p.combat_system}\nSinh tồn: {p.survival_system}\n"
            f"Quy luật: {p.rules}")
