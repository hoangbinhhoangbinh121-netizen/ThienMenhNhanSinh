from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import svc
from cogs.libcommon import detail_embed, list_embed, name_autocomplete
from simulation.engine import SimulationError

TABLE = "player_techniques"


class ThanThong(commands.GroupCog, group_name="thanthong", group_description="Thần Thông Điện"):
    @app_commands.command(name="danhsach", description="Danh sách thần thông")
    async def danhsach(self, interaction: discord.Interaction, trang: int = 1):
        await interaction.response.send_message(embed=await list_embed(svc(interaction), interaction.user.id, TABLE, trang), ephemeral=True)

    @app_commands.command(name="thongtin", description="Thông tin một thần thông")
    @app_commands.autocomplete(ten=name_autocomplete(TABLE))
    async def thongtin(self, interaction: discord.Interaction, ten: str):
        s = svc(interaction)
        a = await s.library.find_by_name(interaction.user.id, TABLE, ten)
        if not a:
            raise SimulationError("Không tìm thấy thần thông.")
        await interaction.response.send_message(embed=await detail_embed(s, a), ephemeral=True)

    @app_commands.command(name="trangthai", description="Tổng quan trạng thái các thần thông")
    async def trangthai(self, interaction: discord.Interaction):
        s = svc(interaction)
        rows = await s.db.fetch("SELECT status, count(*) n FROM player_techniques WHERE user_id=$1 GROUP BY status", interaction.user.id)
        txt = "\n".join(f"• {r['status']}: {r['n']}" for r in rows) or "Chưa có thần thông nào."
        await interaction.response.send_message(embed=discord.Embed(title="Thần Thông Điện", description=txt), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ThanThong())
