from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import (DIFFICULTY_CHOICES, era_autocomplete, identity_autocomplete, paged, race_autocomplete, svc, world_autocomplete)
from simulation.engine import FORMS, SimulationError
from ui import embeds
from ui.views import ConfirmView, CreationView, TurnView, result_embed, scene_payload


async def build_status(s, user_id: int):
    d = await s.engine.scene(user_id)
    if not d:
        return None
    life, ch = d["life"], d["character"]
    w = s.registry.get(life["world_key"])
    rel = [dict(r) for r in await s.db.fetch(
        """SELECT n.name, r.relation, r.affinity FROM character_relations r JOIN npcs n USING(npc_id)
           WHERE r.character_id=$1 AND n.alive ORDER BY abs(r.affinity) DESC LIMIT 8""", ch.character_id)]
    return embeds.status_embed(ch, w.adapter, w.profile, life, d["age_text"], d["calendar"], rel)


class NhanSinh(commands.GroupCog, group_name="nhansinh", group_description="Nhân sinh – mô phỏng một đời người"):
    @app_commands.command(name="batdau", description="Bắt đầu một nhân sinh mới (tốn Linh Thạch Ngoại Giới)")
    @app_commands.describe(the_gioi="Thế giới", do_kho="Độ khó", thoi_dai="Thời đại (tuỳ chọn)", chung_toc="Chủng tộc (tuỳ chọn)",
                           than_phan="Thân phận (tuỳ chọn)", luan_hoi="Hình thức chuyển thế (mặc định: ngẫu nhiên)")
    @app_commands.autocomplete(the_gioi=world_autocomplete, thoi_dai=era_autocomplete, chung_toc=race_autocomplete, than_phan=identity_autocomplete)
    @app_commands.choices(do_kho=DIFFICULTY_CHOICES, luan_hoi=[app_commands.Choice(name=v, value=k) for k, v in FORMS.items()])
    async def batdau(self, interaction: discord.Interaction, the_gioi: str, do_kho: str = "thuong", thoi_dai: str | None = None,
                     chung_toc: str | None = None, than_phan: str | None = None, luan_hoi: str = "random"):
        s = svc(interaction)
        if not s.registry.has(the_gioi):
            raise SimulationError("Thế giới không tồn tại.")
        await interaction.response.defer(ephemeral=True)
        params = dict(world_key=the_gioi, difficulty=do_kho, era=thoi_dai, race=chung_toc, identity=than_phan, form=luan_hoi)
        pv = await s.engine.preview_creation(interaction.user.id, **params)
        w = s.registry.get(the_gioi)
        bal, held = await s.wallet.balance(interaction.user.id)
        await interaction.followup.send(embed=embeds.creation_embed(pv, w.profile, w.adapter, bal, held), view=CreationView(s, interaction.user.id, pv, params), ephemeral=True)

    @app_commands.command(name="tieptuc", description="Tiếp tục nhân sinh đang diễn ra")
    async def tieptuc(self, interaction: discord.Interaction):
        s = svc(interaction)
        e, view = await scene_payload(s, interaction.user.id)
        if e is None:
            raise SimulationError("Bạn chưa có nhân sinh nào. Dùng /nhansinh batdau.")
        await interaction.response.send_message(embed=e, view=view, ephemeral=True)

    @app_commands.command(name="hanhdong", description="Thực hiện một hành động tự do")
    @app_commands.describe(noidung="Bạn muốn làm gì?")
    async def hanhdong(self, interaction: discord.Interaction, noidung: app_commands.Range[str, 3, 300]):
        s = svc(interaction)
        await interaction.response.defer(ephemeral=True)
        r = await s.engine.take_turn(interaction.user.id, free_text=noidung)
        d = await s.db.fetchrow("SELECT w.name AS wn, c.name AS cn FROM lifetimes l JOIN worlds w USING(world_id) JOIN characters c USING(lifetime_id) WHERE l.lifetime_id=$1", r.lifetime_id)
        await interaction.followup.send(embed=result_embed(s, r, d["wn"], d["cn"]), view=None if r.died else TurnView(s, interaction.user.id, r.choices), ephemeral=True)

    @app_commands.command(name="trangthai", description="Xem trạng thái nhân vật")
    async def trangthai(self, interaction: discord.Interaction):
        e = await build_status(svc(interaction), interaction.user.id)
        if e is None:
            raise SimulationError("Bạn chưa có nhân sinh nào đang diễn ra.")
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="lichsu", description="Lịch sử nhân sinh hiện tại (hoặc gần nhất)")
    @app_commands.describe(trang="Trang")
    async def lichsu(self, interaction: discord.Interaction, trang: int = 1):
        s = svc(interaction)
        row = await s.db.fetchrow("SELECT lifetime_id FROM lifetimes WHERE user_id=$1 ORDER BY (status='active') DESC, created_at DESC LIMIT 1", interaction.user.id)
        if not row:
            raise SimulationError("Bạn chưa có nhân sinh nào.")
        rows = await s.db.fetch(
            """SELECT h.turn, h.game_seconds, h.summary FROM character_history h JOIN characters c USING(character_id)
               WHERE c.lifetime_id=$1 ORDER BY h.history_id DESC""", row["lifetime_id"])
        lines = [f"`{r['turn']:>3}` {s.time.format_age(r['game_seconds'])}: {embeds.cut(r['summary'], 150)}" for r in rows]
        text, pages = paged(lines, trang, 8)
        await interaction.response.send_message(embed=discord.Embed(title="Lịch sử nhân sinh", description=text, color=embeds.GREY).set_footer(text=f"Trang {min(trang, pages)}/{pages}"), ephemeral=True)

    @app_commands.command(name="ketthuc", description="Chủ động kết thúc nhân sinh hiện tại")
    async def ketthuc(self, interaction: discord.Interaction):
        s = svc(interaction)
        if not await s.engine.active_lifetime(interaction.user.id):
            raise SimulationError("Bạn không có nhân sinh nào đang diễn ra.")

        async def yes(i: discord.Interaction):
            f = await s.engine.end_lifetime(i.user.id)
            await i.edit_original_response(content=None, embed=embeds.final_embed(f, ""), view=None)

        await interaction.response.send_message("Kết thúc nhân sinh này? Kết cục sẽ là **Thất bại** và không thể hoàn tác (Linh Thạch đã dùng không được hoàn lại).",
                                                view=ConfirmView(interaction.user.id, yes, "Kết thúc"), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(NhanSinh(bot))
