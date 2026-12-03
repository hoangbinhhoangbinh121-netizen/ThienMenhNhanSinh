from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from achievements.service import ACHIEVEMENTS
from cogs.common import svc
from economy.currency import format_linh_thach
from inheritance.library import TABLES, TABLE_LABEL
from simulation.engine import SimulationError
from ui import embeds
from ui.icons import icon


class NgoaiGioi(commands.GroupCog, group_name="ngoigioi", group_description="Ngoại Giới – tài khoản vĩnh viễn của bạn"):
    @app_commands.command(name="tongquan", description="Tổng quan Ngoại Giới")
    async def tongquan(self, interaction: discord.Interaction):
        s = svc(interaction)
        uid = interaction.user.id
        bal, held = await s.wallet.balance(uid)
        pr = await s.db.fetchrow("SELECT * FROM player_profiles WHERE user_id=$1", uid)
        e = discord.Embed(title=f"{icon('ngoai_gioi')} Ngoại Giới · 天外之境", color=embeds.GOLD, description=f"Linh Thạch: **{format_linh_thach(bal - held)}**")
        for t in TABLES:
            e.add_field(name=TABLE_LABEL[t], value=str(await s.library.count(uid, t, "owned")), inline=True)
        titles = await s.db.fetchval("SELECT count(*) FROM player_titles WHERE user_id=$1", uid)
        e.add_field(name="Danh hiệu", value=str(titles), inline=True)
        e.add_field(name="Nhân sinh", value=f"{pr['lifetimes_started']} bắt đầu · {pr['lifetimes_completed']} hoàn tất · {pr['total_turns']} lượt", inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="hoso", description="Hồ sơ người chơi")
    async def hoso(self, interaction: discord.Interaction):
        s = svc(interaction)
        uid = interaction.user.id
        rows = await s.db.fetch(
            """SELECT w.name, l.status, l.ending_type, l.turns, l.created_at FROM lifetimes l JOIN worlds w USING(world_id)
               WHERE l.user_id=$1 ORDER BY l.created_at DESC LIMIT 8""", uid)
        eq = await s.db.fetchval("SELECT name FROM player_titles WHERE user_id=$1 AND equipped LIMIT 1", uid)
        txt = "\n".join(f"• {r['name']} – {'đang diễn ra' if r['status'] == 'active' else r['ending_type']} ({r['turns']} lượt)" for r in rows) or "Chưa có nhân sinh nào."
        e = discord.Embed(title=interaction.user.display_name + (f" · {eq}" if eq else ""), description=txt, color=embeds.JADE)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="thanh_tuu", description="Thành tựu đã đạt")
    async def thanh_tuu(self, interaction: discord.Interaction):
        s = svc(interaction)
        got = {r["achievement_key"] for r in await s.db.fetch("SELECT achievement_key FROM player_achievements WHERE user_id=$1", interaction.user.id)}
        lines = [f"{'🏆' if k in got else '▫️'} **{a.name}** – {a.description} *(+{a.reward:,})*" for k, a in ACHIEVEMENTS.items()]
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('thanh_tuu')} Thành tựu", description="\n".join(lines), color=embeds.GOLD), ephemeral=True)

    @app_commands.command(name="danh_hieu", description="Danh hiệu – xem hoặc trang bị")
    @app_commands.describe(trang_bi="Tên danh hiệu muốn trang bị (bỏ trống để xem danh sách)")
    async def danh_hieu(self, interaction: discord.Interaction, trang_bi: str | None = None):
        s = svc(interaction)
        uid = interaction.user.id
        if trang_bi:
            row = await s.db.fetchrow("SELECT title_key FROM player_titles WHERE user_id=$1 AND name ILIKE $2", uid, trang_bi)
            if not row:
                raise SimulationError("Bạn chưa có danh hiệu này.")
            async with s.db.transaction() as conn:
                await conn.execute("UPDATE player_titles SET equipped=false WHERE user_id=$1", uid)
                await conn.execute("UPDATE player_titles SET equipped=true WHERE user_id=$1 AND title_key=$2", uid, row["title_key"])
        rows = await s.db.fetch("SELECT name, equipped FROM player_titles WHERE user_id=$1 ORDER BY unlocked_at", uid)
        txt = "\n".join(f"{'⭐' if r['equipped'] else '•'} {r['name']}" for r in rows) or "Chưa có danh hiệu. Hoàn thành thành tựu để nhận."
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('danh_hieu')} Danh hiệu", description=txt, color=embeds.GOLD), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(NgoaiGioi())
