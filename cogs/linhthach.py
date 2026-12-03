from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import paged, svc
from economy.currency import format_linh_thach
from ui import embeds
from ui.icons import icon


class LinhThach(commands.GroupCog, group_name="linhthach", group_description="Linh Thạch Ngoại Giới"):
    @app_commands.command(name="sodu", description="Xem số dư Linh Thạch")
    async def sodu(self, interaction: discord.Interaction):
        bal, held = await svc(interaction).wallet.balance(interaction.user.id)
        e = discord.Embed(title=f"{icon('linh_thach')} Linh Thạch · Ngoại Giới", color=embeds.GOLD, description=f"Số dư: **{format_linh_thach(bal)}**")
        if held:
            e.add_field(name="Đang giữ chỗ", value=format_linh_thach(held))
            e.add_field(name="Khả dụng", value=format_linh_thach(bal - held))
        e.set_footer(text="Linh Thạch chỉ dùng để vận hành mô phỏng ở Ngoại Giới – mỗi thế giới có tiền tệ riêng bên trong.")
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="lichsu", description="Lịch sử giao dịch")
    async def lichsu(self, interaction: discord.Interaction, trang: int = 1):
        rows = await svc(interaction).wallet.history(interaction.user.id, 100)
        icon = {"spend": "➖", "earn": "➕", "admin_grant": "🎁", "admin_revoke": "⛔"}
        lines = [f"{icon.get(r['kind'], '•')} `{r['amount']:>9,}` {r['reason'][:50]}" + (" *(chờ)*" if r["status"] == "pending" else "") + f" · <t:{int(r['created_at'].timestamp())}:R>" for r in rows]
        text, pages = paged(lines, trang, 10)
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('linh_thach')} Lịch sử Linh Thạch", description=text, color=embeds.GREY).set_footer(text=f"Trang {min(trang, pages)}/{pages}"), ephemeral=True)

    @app_commands.command(name="thongke", description="Thống kê thu chi")
    async def thongke(self, interaction: discord.Interaction):
        st = await svc(interaction).wallet.stats(interaction.user.id)
        e = discord.Embed(title=f"{icon('thong_ke')} Thống kê Linh Thạch", color=embeds.GOLD)
        e.add_field(name="Tổng thu", value=format_linh_thach(st["total_earned"]), inline=False)
        e.add_field(name="Tổng chi", value=format_linh_thach(st["total_spent"]), inline=False)
        e.add_field(name="Số dư", value=format_linh_thach(st["balance"]), inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(LinhThach())
