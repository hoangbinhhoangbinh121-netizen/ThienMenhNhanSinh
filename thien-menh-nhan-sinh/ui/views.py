from __future__ import annotations

import discord

from bot.services import Services
from simulation.engine import SimulationError, TurnResult
from ui import embeds

PAGE_TIMEOUT = 900


class OwnerView(discord.ui.View):
    def __init__(self, owner_id: int, timeout: float = PAGE_TIMEOUT):
        super().__init__(timeout=timeout)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Đây không phải nhân sinh của bạn.", ephemeral=True)
            return False
        return True


async def scene_payload(s: Services, user_id: int) -> tuple[discord.Embed | None, discord.ui.View | None]:
    d = await s.engine.scene(user_id)
    if not d:
        return None, None
    life, ch, sc = d["life"], d["character"], d["scene"]
    e = embeds.scene_embed(life["world_name"], ch.name, sc.get("narrative", ""), sc.get("choices", []), d["age_text"], d["calendar"])
    return e, TurnView(s, user_id, sc.get("choices", []))


def result_embed(s: Services, r: TurnResult, world_name: str, char_name: str) -> discord.Embed:
    if r.died and r.final:
        e = embeds.final_embed(r.final, char_name)
        e.description = f"{r.narrative}\n\n{r.final['summary']}"[:4000]
        return e
    return embeds.scene_embed(world_name, char_name, r.narrative, r.choices, r.age_text, r.calendar, r.notes, r.world_notes, r.time_spent)


class TurnView(OwnerView):
    def __init__(self, s: Services, owner_id: int, choices: list[dict]):
        super().__init__(owner_id)
        self.s = s
        for i in range(min(5, len(choices))):
            b = discord.ui.Button(label=str(i + 1), style=discord.ButtonStyle.primary, row=0)
            b.callback = self._make(i)
            self.add_item(b)
        free = discord.ui.Button(label="✍ Hành động tự do", style=discord.ButtonStyle.secondary, row=1)
        free.callback = self._free
        status = discord.ui.Button(label="📜 Trạng thái", style=discord.ButtonStyle.secondary, row=1)
        status.callback = self._status
        self.add_item(free)
        self.add_item(status)

    def _make(self, idx: int):
        async def cb(interaction: discord.Interaction):
            await self._run(interaction, choice_index=idx)
        return cb

    async def _free(self, interaction: discord.Interaction):
        await interaction.response.send_modal(FreeActionModal(self))

    async def _status(self, interaction: discord.Interaction):
        from cogs.nhansinh import build_status
        e = await build_status(self.s, interaction.user.id)
        await interaction.response.send_message(embed=e, ephemeral=True) if e else await interaction.response.send_message("Không có nhân sinh đang diễn ra.", ephemeral=True)

    async def _run(self, interaction: discord.Interaction, *, choice_index: int | None = None, free_text: str | None = None, modal: bool = False):
        for item in self.children:
            item.disabled = True
        if modal:
            await interaction.response.edit_message(view=self)
        else:
            await interaction.response.edit_message(view=self)
        try:
            r = await self.s.engine.take_turn(interaction.user.id, choice_index=choice_index, free_text=free_text)
        except SimulationError as err:
            for item in self.children:
                item.disabled = False
            await interaction.edit_original_response(view=self)
            await interaction.followup.send(str(err), ephemeral=True)
            return
        d = await self.s.db.fetchrow("SELECT w.name AS wn, c.name AS cn FROM lifetimes l JOIN worlds w USING(world_id) JOIN characters c USING(lifetime_id) WHERE l.lifetime_id=$1", r.lifetime_id)
        e = result_embed(self.s, r, d["wn"], d["cn"])
        view = None if r.died else TurnView(self.s, interaction.user.id, r.choices)
        await interaction.edit_original_response(embed=e, view=view)
        self.stop()


class FreeActionModal(discord.ui.Modal, title="Hành động tự do"):
    action = discord.ui.TextInput(label="Bạn muốn làm gì?", style=discord.TextStyle.paragraph, min_length=3, max_length=300,
                                  placeholder="Ví dụ: Lẻn vào thư khố của tông môn khi đêm xuống…")

    def __init__(self, parent: TurnView):
        super().__init__()
        self.parent = parent

    async def on_submit(self, interaction: discord.Interaction):
        for item in self.parent.children:
            item.disabled = True
        await interaction.response.edit_message(view=self.parent)
        try:
            r = await self.parent.s.engine.take_turn(interaction.user.id, free_text=str(self.action))
        except SimulationError as err:
            for item in self.parent.children:
                item.disabled = False
            await interaction.edit_original_response(view=self.parent)
            await interaction.followup.send(str(err), ephemeral=True)
            return
        d = await self.parent.s.db.fetchrow("SELECT w.name AS wn, c.name AS cn FROM lifetimes l JOIN worlds w USING(world_id) JOIN characters c USING(lifetime_id) WHERE l.lifetime_id=$1", r.lifetime_id)
        e = result_embed(self.parent.s, r, d["wn"], d["cn"])
        view = None if r.died else TurnView(self.parent.s, interaction.user.id, r.choices)
        await interaction.edit_original_response(embed=e, view=view)
        self.parent.stop()


class CreationView(OwnerView):
    def __init__(self, s: Services, owner_id: int, pv, params: dict):
        super().__init__(owner_id)
        self.s, self.pv, self.params = s, pv, params

    async def _render(self, interaction: discord.Interaction, pv):
        w = self.s.registry.get(pv.world_key)
        bal, held = await self.s.wallet.balance(interaction.user.id)
        await interaction.edit_original_response(embed=embeds.creation_embed(pv, w.profile, w.adapter, bal, held), view=self)

    @discord.ui.button(label="✔ Xác nhận khởi tạo", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(view=self)
        try:
            await self.s.engine.confirm_creation(interaction.user.id, self.pv.token)
        except SimulationError as err:
            for item in self.children:
                item.disabled = False
            await interaction.edit_original_response(view=self)
            await interaction.followup.send(str(err), ephemeral=True)
            return
        except Exception:
            import logging
            logging.getLogger(__name__).exception("confirm_creation lỗi ngoài dự kiến")
            for item in self.children:
                item.disabled = False
            await interaction.edit_original_response(view=self)
            await interaction.followup.send("Có lỗi hệ thống khi khởi tạo. Linh Thạch của bạn chưa bị trừ – hãy bấm Xác nhận lại sau ít phút.", ephemeral=True)
            return
        e, view = await scene_payload(self.s, interaction.user.id)
        await interaction.edit_original_response(embed=e, view=view)
        self.stop()

    @discord.ui.button(label="🎲 Gieo lại", style=discord.ButtonStyle.secondary)
    async def reroll(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        try:
            self.pv = await self.s.engine.preview_creation(interaction.user.id, **self.params)
        except SimulationError as err:
            await interaction.followup.send(str(err), ephemeral=True)
            return
        await self._render(interaction, self.pv)

    @discord.ui.button(label="✖ Hủy", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.s.cache.delete(f"preview:{self.pv.token}")
        await interaction.response.edit_message(content="Đã hủy. Chưa mất Linh Thạch nào.", embed=None, view=None)
        self.stop()


class ConfirmView(OwnerView):
    def __init__(self, owner_id: int, on_yes, label: str = "Xác nhận"):
        super().__init__(owner_id, timeout=120)
        self.on_yes = on_yes
        self.children[0].label = label

    @discord.ui.button(label="Xác nhận", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await self.on_yes(interaction)
        self.stop()

    @discord.ui.button(label="Thôi", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Đã hủy.", embed=None, view=None)
        self.stop()
