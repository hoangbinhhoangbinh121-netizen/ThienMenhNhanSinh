from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import svc
from cogs.libcommon import detail_embed, list_embed, name_autocomplete
from simulation.engine import SimulationError

TABLE = "player_artifacts"


class VanBaoCac(commands.Cog):
    @app_commands.command(name="vanbaocac", description="Vạn Bảo Các – kho vật phẩm, pháp bảo, di vật")
    async def vanbaocac(self, interaction: discord.Interaction, trang: int = 1):
        await interaction.response.send_message(embed=await list_embed(svc(interaction), interaction.user.id, TABLE, trang), ephemeral=True)


class PhapBao(commands.GroupCog, group_name="phapbao", group_description="Pháp bảo & vật phẩm Ngoại Giới"):
    @app_commands.command(name="danhsach", description="Danh sách vật phẩm")
    async def danhsach(self, interaction: discord.Interaction, trang: int = 1):
        await interaction.response.send_message(embed=await list_embed(svc(interaction), interaction.user.id, TABLE, trang), ephemeral=True)

    @app_commands.command(name="thongtin", description="Thông tin một vật phẩm")
    @app_commands.autocomplete(ten=name_autocomplete(TABLE))
    async def thongtin(self, interaction: discord.Interaction, ten: str):
        s = svc(interaction)
        a = await s.library.find_by_name(interaction.user.id, TABLE, ten)
        if not a:
            raise SimulationError("Không tìm thấy vật phẩm.")
        await interaction.response.send_message(embed=await detail_embed(s, a), ephemeral=True)

    @app_commands.command(name="taisan", description="Tài sản theo thế giới nguồn gốc (vật phẩm không lẫn giữa các thế giới)")
    async def taisan(self, interaction: discord.Interaction):
        s = svc(interaction)
        rows = await s.db.fetch("SELECT world_key, count(*) n, sum(quantity) q FROM player_artifacts WHERE user_id=$1 AND status IN ('owned','carried') GROUP BY world_key ORDER BY world_key", interaction.user.id)
        txt = "\n".join(f"• **{s.registry.get(r['world_key']).profile.name if s.registry.has(r['world_key']) else r['world_key']}**: {r['n']} loại / {r['q']} món" for r in rows) or "Chưa có vật phẩm."
        await interaction.response.send_message(embed=discord.Embed(title="Tài sản Vạn Bảo Các", description=txt, color=0xC9A227), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(VanBaoCac())
    await bot.add_cog(PhapBao())
