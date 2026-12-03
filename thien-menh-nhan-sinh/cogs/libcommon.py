from __future__ import annotations

import discord
from discord import app_commands

from cogs.common import svc
from inheritance.library import TABLE_LABEL
from ui import embeds
from ui.icons import TABLE_ICON, icon
from worlds.shared.compatibility import LEVEL_NAMES


async def list_embed(s, user_id: int, table: str, page: int, kind: str | None = None) -> discord.Embed:
    per = 10
    total = await s.library.count(user_id, table, None)
    rows = await s.library.list(user_id, table, status=None, limit=per, offset=(max(page, 1) - 1) * per)
    rows = [r for r in rows if kind is None or r["kind"] == kind]
    pages = max(1, -(-total // per))
    body = "\n".join(f"{i + 1}. {embeds.asset_line(r)}" for i, r in enumerate(rows)) or "*Chưa có gì. Hãy trải qua nhân sinh rồi thu hồi di sản (`/disan thuhoi`).*"
    return discord.Embed(title=f"{icon(TABLE_ICON[table])} {TABLE_LABEL[table]}", description=body, color=embeds.JADE).set_footer(text=f"Trang {min(page, pages)}/{pages} · {total} mục · 🧳 = đang mang trong nhân sinh")


async def detail_embed(s, a: dict) -> discord.Embed:
    p = s.registry.get(a["world_key"]).profile if s.registry.has(a["world_key"]) else None
    e = discord.Embed(title=a["name"], color=embeds.GOLD, description=(a.get("payload") or {}).get("description", ""))
    e.add_field(name="Nguồn gốc", value=p.name if p else a["world_key"], inline=True)
    e.add_field(name="Hệ sức mạnh", value=a["family"], inline=True)
    e.add_field(name="Phẩm cấp", value=a.get("grade_name") or str(a["grade"]), inline=True)
    e.add_field(name="ID", value=f"`{a['asset_key']}`", inline=False)
    pl = a.get("payload") or {}
    if pl.get("layers"):
        e.add_field(name="Số tầng", value=str(pl["layers"]), inline=True)
    e.add_field(name="Xuyên thế giới", value="Có" if a["cross_world"] else "Không", inline=True)
    e.add_field(name="Trạng thái", value={"owned": "Sở hữu", "carried": "Đang mang trong nhân sinh", "lost": "Thất lạc", "destroyed": "Đã hủy"}[a["status"]], inline=True)
    return e


def name_autocomplete(table: str):
    async def ac(interaction: discord.Interaction, current: str):
        s = svc(interaction)
        rows = await s.db.fetch(f"SELECT name FROM {table} WHERE user_id=$1 AND name ILIKE $2 ORDER BY grade DESC LIMIT 25", interaction.user.id, f"%{current}%")
        return [app_commands.Choice(name=r["name"][:100], value=r["name"][:100]) for r in rows]
    return ac


async def compat_text(s, a: dict, world_key: str) -> str:
    target = s.registry.get(world_key).profile
    res = s.compat.evaluate(s.library.descriptor(a), target)
    return f"**{res.label}**" + (f" (sức mạnh ≈ {int(res.power_ratio * 100)}%)" if res.usable and res.power_ratio < 1 else "") + "\n" + "\n".join(f"• {r}" for r in res.reasons)
