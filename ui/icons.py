"""Emoji pixel-art của bot (Application Emojis). Chưa tải lên được thì dùng emoji Unicode dự phòng."""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "emojis"

FALLBACK = {
    "linh_thach": "💎", "tang_kinh_cac": "📕", "than_thong": "⚡", "van_bao_cac": "🧰", "the_chat": "❤️", "di_san": "📜", "luan_hoi": "☯️",
    "ngoai_gioi": "🌀", "nhan_sinh": "⏳", "the_gioi": "🌍", "admin": "⚙️", "thanh_tuu": "🏆", "danh_hieu": "👑", "npc": "🙂", "thoi_gian": "🕰️",
    "ai": "🤖", "ok": "✅", "loi": "❌", "canh_gioi": "⏫", "tai_san": "💰", "dot_pha": "💥", "phap_bao": "🔮", "the_luc": "🚩", "ban_do": "🗺️",
    "bien_co": "⚠️", "dinh_menh": "🌟", "truyen_thua": "🗝️", "sao_luu": "💾", "thong_ke": "📊",
    "w_mortal": "🏠", "w_wuxia": "🗡️", "w_cultivation": "⛰️", "w_magic": "🪄", "w_fantasy": "🛡️", "w_apocalypse": "☢️",
    "w_primordial": "🪓", "w_mythology": "🏛️", "w_multiverse": "🌌",
}
TABLE_ICON = {"player_cultivation_library": "tang_kinh_cac", "player_techniques": "than_thong", "player_skills": "tang_kinh_cac",
              "player_artifacts": "van_bao_cac", "player_physiques": "the_chat"}
_custom: dict[str, str] = {}


def icon(key: str) -> str:
    """icon('linh_thach') → '<:tm_linh_thach:123…>' nếu đã đồng bộ, ngược lại emoji Unicode."""
    return _custom.get(key) or FALLBACK.get(key, "▫️")


def world_icon(world_key: str) -> str:
    return icon(f"w_{world_key}")


async def sync_icons(bot, upload_missing: bool = True) -> int:
    """Nạp Application Emojis của bot; tự tải lên những emoji còn thiếu từ assets/emojis."""
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8")) if (ASSETS / "manifest.json").exists() else []
    existing = {e.name: e for e in await bot.fetch_application_emojis()}
    for m in manifest:
        if m["name"] not in existing and upload_missing:
            try:
                existing[m["name"]] = await bot.create_application_emoji(name=m["name"], image=(ASSETS / m["file"]).read_bytes())
            except Exception as e:  # không để lỗi emoji chặn khởi động
                log.warning("Không tải được emoji %s: %s", m["name"], e)
    for m in manifest:
        if m["name"] in existing:
            _custom[m["key"]] = str(existing[m["name"]])
    log.info("Đã nạp %d/%d emoji pixel", len(_custom), len(manifest))
    return len(_custom)
