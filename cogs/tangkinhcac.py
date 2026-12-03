from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import svc, world_autocomplete
from cogs.libcommon import compat_text, detail_embed, list_embed, name_autocomplete
from simulation.engine import SimulationError

TABLE = "player_cultivation_library"


class TangKinhCac(commands.Cog):
    @app_commands.command(name="tangkinhcac", description="Tàng Kinh Các – kho công pháp & tri thức của bạn")
    async def tangkinhcac(self, interaction: discord.Interaction, trang: int = 1):
        s = svc(interaction)
        e = await list_embed(s, interaction.user.id, TABLE, trang)
        e2 = await list_embed(s, interaction.user.id, "player_skills", 1)
        await interaction.response.send_message(embeds=[e, e2], ephemeral=True)


class CongPhap(commands.GroupCog, group_name="congphap", group_description="Công pháp trong Tàng Kinh Các"):
    @app_commands.command(name="danhsach", description="Danh sách công pháp")
    async def danhsach(self, interaction: discord.Interaction, trang: int = 1):
        await interaction.response.send_message(embed=await list_embed(svc(interaction), interaction.user.id, TABLE, trang), ephemeral=True)

    @app_commands.command(name="thongtin", description="Thông tin một công pháp")
    @app_commands.autocomplete(ten=name_autocomplete(TABLE))
    async def thongtin(self, interaction: discord.Interaction, ten: str):
        s = svc(interaction)
        a = await s.library.find_by_name(interaction.user.id, TABLE, ten)
        if not a:
            raise SimulationError("Không tìm thấy công pháp.")
        await interaction.response.send_message(embed=await detail_embed(s, a), ephemeral=True)

    @app_commands.command(name="linhngo", description="Xem điều kiện lĩnh ngộ/sử dụng công pháp ở một thế giới")
    @app_commands.describe(ten="Công pháp", the_gioi="Thế giới muốn mang đến")
    @app_commands.autocomplete(ten=name_autocomplete(TABLE), the_gioi=world_autocomplete)
    async def linhngo(self, interaction: discord.Interaction, ten: str, the_gioi: str):
        s = svc(interaction)
        a = await s.library.find_by_name(interaction.user.id, TABLE, ten)
        if not a or not s.registry.has(the_gioi):
            raise SimulationError("Không tìm thấy công pháp hoặc thế giới.")
        e = await detail_embed(s, a)
        e.add_field(name=f"Ở {s.registry.get(the_gioi).profile.name}", value=await compat_text(s, a, the_gioi), inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(TangKinhCac())
    await bot.add_cog(CongPhap())
