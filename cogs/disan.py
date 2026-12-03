from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import paged, svc
from inheritance.claims import ClaimError
from inheritance.library import KIND_TABLE, TABLES, TABLE_LABEL
from inheritance.loadout import LoadoutError
from simulation.engine import SimulationError
from ui import embeds
from ui.icons import icon
from ui.views import ConfirmView
from worlds.shared.compatibility import LEVEL_NAMES, Level


class DiSan(commands.GroupCog, group_name="disan", group_description="Di Sản Điện – thu hồi thành tựu các kiếp trước"):
    @app_commands.command(name="tongquan", description="Di sản đang chờ thu hồi")
    async def tongquan(self, interaction: discord.Interaction):
        s = svc(interaction)
        pend = await s.disan.pending_lifetimes(interaction.user.id)
        txt = "\n".join(f"• **{p['world_name']}** – {p['ending_type']} · {p['n']} tài sản chờ thu hồi" for p in pend) or "Không có di sản nào đang chờ."
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('di_san')} Di Sản Điện", description=txt + "\n\nDùng `/disan thuhoi` để thu hồi.", color=embeds.GOLD), ephemeral=True)

    @app_commands.command(name="thuhoi", description="Thu hồi di sản từ nhân sinh đã kết thúc (mỗi tài sản đúng một lần)")
    async def thuhoi(self, interaction: discord.Interaction):
        s = svc(interaction)
        rows = await s.disan.available(interaction.user.id, limit=40)
        if not rows:
            raise SimulationError("Không có di sản nào có thể thu hồi.")
        lines = [f"• **{r['name']}** ({r['asset_kind']}, phẩm {r['grade']})" for r in rows[:15]]
        lids = sorted({str(r["lifetime_id"]) for r in rows})

        async def yes(i: discord.Interaction):
            claimed, errors = [], 0
            for lid in lids:
                try:
                    claimed += await s.disan.claim_all(i.user.id, lid)
                except ClaimError:
                    errors += 1
            txt = "\n".join(f"✅ {c['name']} → {TABLE_LABEL[c['table']]}" for c in claimed[:20]) or "Không thu hồi được gì."
            await i.edit_original_response(content=None, embed=discord.Embed(title="Đã thu hồi di sản", description=txt, color=embeds.JADE), view=None)

        await interaction.response.send_message(embed=discord.Embed(title="Di sản có thể thu hồi", description="\n".join(lines) + f"\n\nTổng: **{len(rows)}**", color=embeds.GOLD),
                                                view=ConfirmView(interaction.user.id, yes, "Thu hồi tất cả"), ephemeral=True)

    @app_commands.command(name="lichsu", description="Các kiếp đã trải qua")
    async def lichsu(self, interaction: discord.Interaction, trang: int = 1):
        s = svc(interaction)
        rows = await s.db.fetch(
            """SELECT l.form, l.ending_summary, l.ended_at, w.name FROM lifetimes l JOIN worlds w USING(world_id)
               WHERE l.user_id=$1 AND l.status='ended' ORDER BY l.ended_at DESC""", interaction.user.id)
        lines = [f"**{r['name']}** – {embeds.cut(r['ending_summary'], 160)}" for r in rows]
        text, pages = paged(lines, trang, 6)
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('luan_hoi')} Luân hồi lục", description=text, color=embeds.GREY).set_footer(text=f"Trang {min(trang, pages)}/{pages}"), ephemeral=True)


class TruyenThua(commands.GroupCog, group_name="truyenthua", group_description="Bộ truyền thừa mang vào nhân sinh mới"):
    @app_commands.command(name="tongquan", description="Xem bộ truyền thừa hiện tại")
    async def tongquan(self, interaction: discord.Interaction):
        s = svc(interaction)
        items = await s.loadout.list(interaction.user.id)
        txt = "\n".join(f"• {embeds.asset_line(a)}" for _, a in items) or "Trống. Dùng `/truyenthua cauhinh`."
        await interaction.response.send_message(embed=discord.Embed(title=f"{icon('truyen_thua')} Bộ truyền thừa", description=txt + "\n\nSố suất tuỳ độ khó & thế giới. Kích hoạt bằng `/nhansinh batdau luan_hoi:Chuyển thế có di sản`.", color=embeds.GOLD), ephemeral=True)

    @app_commands.command(name="cauhinh", description="Thêm/bớt tài sản trong bộ truyền thừa")
    @app_commands.describe(hanh_dong="Thêm, gỡ hoặc xóa hết", kho="Kho chứa tài sản", ten="Tên tài sản")
    @app_commands.choices(hanh_dong=[app_commands.Choice(name="Thêm", value="add"), app_commands.Choice(name="Gỡ", value="remove"), app_commands.Choice(name="Xóa hết", value="clear")],
                          kho=[app_commands.Choice(name=TABLE_LABEL[t], value=t) for t in TABLES])
    async def cauhinh(self, interaction: discord.Interaction, hanh_dong: str, kho: str = "player_cultivation_library", ten: str | None = None):
        s = svc(interaction)
        uid = interaction.user.id
        try:
            if hanh_dong == "clear":
                await s.loadout.clear(uid)
            else:
                if not ten:
                    raise SimulationError("Hãy nhập tên tài sản.")
                a = await s.library.find_by_name(uid, kho, ten)
                if not a:
                    raise SimulationError("Không tìm thấy tài sản trong kho đó.")
                if hanh_dong == "add":
                    await s.loadout.add(uid, kho, str(a["asset_uid"]))
                else:
                    await s.loadout.remove(uid, str(a["asset_uid"]))
        except LoadoutError as e:
            raise SimulationError(str(e)) from None
        items = await s.loadout.list(uid)
        txt = "\n".join(f"• {embeds.asset_line(a)}" for _, a in items) or "Trống."
        await interaction.response.send_message(embed=discord.Embed(title="Bộ truyền thừa đã cập nhật", description=txt, color=embeds.JADE), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(DiSan())
    await bot.add_cog(TruyenThua())
