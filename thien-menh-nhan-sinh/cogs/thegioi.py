from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import paged, svc, world_autocomplete
from simulation.engine import SimulationError
from ui import embeds
from ui.icons import icon, world_icon


def _profile(s, key: str | None):
    if key:
        if not s.registry.has(key):
            raise SimulationError("Thế giới không tồn tại.")
        return s.registry.get(key).profile
    return None


async def _active_world(s, user_id: int, key: str | None):
    """Trả (profile, lifetime_row|None): ưu tiên thế giới được chỉ định, nếu không dùng thế giới của nhân sinh đang diễn ra."""
    life = await s.engine.active_lifetime(user_id)
    p = _profile(s, key) or (s.registry.get(life["world_key"]).profile if life else None)
    if p is None:
        raise SimulationError("Hãy chỉ định thế giới hoặc bắt đầu một nhân sinh.")
    return p, (life if life and life["world_key"] == p.key else None)


class TheGioi(commands.GroupCog, group_name="thegioi", group_description="Thế giới mô phỏng"):
    @app_commands.command(name="danhsach", description="Danh sách các thế giới")
    async def danhsach(self, interaction: discord.Interaction):
        s = svc(interaction)
        lines = [f"{world_icon(w.profile.key)} **{w.profile.name}** ({w.profile.han_name}) – {w.profile.tagline} · **{s.pricing.base_cost(w.profile.key):,}** LT" for w in s.registry.all()]
        await interaction.response.send_message(embed=discord.Embed(title="Các thế giới", description="\n".join(lines), color=embeds.GOLD), ephemeral=True)

    @app_commands.command(name="thongtin", description="Hệ thống riêng của một thế giới")
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    async def thongtin(self, interaction: discord.Interaction, the_gioi: str | None = None):
        s = svc(interaction)
        p, _ = await _active_world(s, interaction.user.id, the_gioi)
        e = discord.Embed(title=f"{world_icon(p.key)} {p.name} · {p.han_name}", description=p.tagline, color=embeds.JADE)
        if p.power_system:
            e.add_field(name=f"Hệ sức mạnh: {p.power_system.name}", value=embeds.cut(" → ".join(r.name for r in p.power_system.realms), 1024), inline=False)
        else:
            e.add_field(name="Hệ sức mạnh", value="Không có (xã hội phàm tục)", inline=False)
        e.add_field(name="Tiền tệ", value=" · ".join(c.name for c in p.currencies), inline=False)
        e.add_field(name="Nghề nghiệp", value=embeds.cut(", ".join(x.name for x in p.professions), 1024), inline=False)
        e.add_field(name="Chủng tộc", value=", ".join(r.name for r in p.races), inline=True)
        e.add_field(name="Tuổi thọ", value=p.lifespan.note or f"~{p.lifespan.base_years} năm", inline=True)
        e.add_field(name="Chiến đấu", value=p.combat_system or "—", inline=False)
        e.add_field(name="Sinh tồn", value=p.survival_system or "—", inline=False)
        e.set_footer(text=f"Chi phí {s.pricing.base_cost(p.key):,} LT · version {p.version}")
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="ban_do", description="Các khu vực của thế giới (đánh dấu nơi bạn đang ở)")
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    async def ban_do(self, interaction: discord.Interaction, the_gioi: str | None = None):
        s = svc(interaction)
        p, life = await _active_world(s, interaction.user.id, the_gioi)
        here = None
        if life:
            here = (await s.engine.load_state(str(life["lifetime_id"]))).location
        lines = [f"{'📍' if r == here else '▫️'} {r}" for r in p.regions]
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('ban_do')} Bản đồ · {p.name}", description="\n".join(lines), color=embeds.JADE), ephemeral=True)

    @app_commands.command(name="lichsu", description="Biến cố của thế giới trong nhân sinh hiện tại")
    async def lichsu(self, interaction: discord.Interaction, trang: int = 1):
        s = svc(interaction)
        life = await s.engine.active_lifetime(interaction.user.id)
        if not life:
            raise SimulationError("Bạn chưa có nhân sinh đang diễn ra.")
        rows = await s.db.fetch("SELECT game_seconds, title FROM simulation_events WHERE lifetime_id=$1 AND scope IN ('world','faction') ORDER BY event_id DESC", life["lifetime_id"])
        lines = [f"`{s.time.format_age(r['game_seconds'])}` {r['title']}" for r in rows]
        text, pages = paged(lines, trang, 10)
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('bien_co')} Sử thế giới", description=text, color=embeds.GREY).set_footer(text=f"Trang {min(trang, pages)}/{pages}"), ephemeral=True)

    @app_commands.command(name="theluc", description="Các thế lực trong nhân sinh hiện tại (hoặc hệ thống thế lực của thế giới)")
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    async def theluc(self, interaction: discord.Interaction, the_gioi: str | None = None):
        s = svc(interaction)
        p, life = await _active_world(s, interaction.user.id, the_gioi)
        if life:
            rows = await s.db.fetch("SELECT name, power, alive FROM lifetime_factions WHERE lifetime_id=$1 ORDER BY alive DESC, power DESC", life["lifetime_id"])
            txt = "\n".join(f"{'🏯' if r['alive'] else '💀'} **{r['name']}** – sức mạnh {r['power']}" for r in rows)
        else:
            txt = "\n".join(f"{t.rank + 1}. {t.name}" for t in p.faction_tiers)
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('the_luc')} Thế lực · {p.name}", description=txt or "—", color=embeds.GOLD), ephemeral=True)

    @app_commands.command(name="khuvuc", description="Khu vực bạn đang ở và những người quanh đó")
    async def khuvuc(self, interaction: discord.Interaction):
        s = svc(interaction)
        life = await s.engine.active_lifetime(interaction.user.id)
        if not life:
            raise SimulationError("Bạn chưa có nhân sinh đang diễn ra.")
        ch = await s.engine.load_state(str(life["lifetime_id"]))
        rows = await s.db.fetch("SELECT name, role FROM npcs WHERE lifetime_id=$1 AND alive AND location=$2 ORDER BY name LIMIT 15", life["lifetime_id"], ch.location)
        txt = "\n".join(f"• {r['name']} – {r['role']}" for r in rows) or "Không có ai bạn quen ở quanh đây."
        await interaction.response.send_message(embed=discord.Embed(title=f"Khu vực: {ch.location}", description=txt, color=embeds.JADE), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(TheGioi())
