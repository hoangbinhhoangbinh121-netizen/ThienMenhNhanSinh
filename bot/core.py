from __future__ import annotations

import logging
import traceback

import discord
from discord import app_commands
from discord.ext import commands

from bot.services import Services, build_services
from config import Settings
from economy.wallet import WalletError
from simulation.engine import SimulationError

log = logging.getLogger("tmns")
COGS = ["nhansinh", "ngoigioi", "linhthach", "tangkinhcac", "thanthong", "vanbaocac", "disan", "thegioi", "admin"]


class TMNSTree(app_commands.CommandTree):
    """Chạy trước MỌI lệnh: tạo ví người chơi (và tặng Linh Thạch khởi đầu đúng 1 lần), chặn ban, giới hạn tần suất."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        s: Services = self.client.services  # type: ignore[attr-defined]
        await s.wallet.ensure_user(interaction.user.id)
        if await s.db.fetchval("SELECT is_banned FROM users WHERE user_id=$1", interaction.user.id):
            await interaction.response.send_message("Tài khoản của bạn đã bị hạn chế.", ephemeral=True)
            return False
        if not await s.limiter.hit("cmd", interaction.user.id, limit=20, window=10):
            await interaction.response.send_message("Bạn thao tác quá nhanh, hãy chậm lại một chút.", ephemeral=True)
            return False
        await s.db.execute("UPDATE users SET last_seen_at=now() WHERE user_id=$1", interaction.user.id)
        return True

    async def on_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        err = getattr(error, "original", error)
        if isinstance(err, (SimulationError, WalletError)):
            msg = str(err)
        elif isinstance(err, app_commands.CheckFailure):
            msg = "Bạn không có quyền dùng lệnh này."
        else:
            log.error("Lệnh lỗi: %s", "".join(traceback.format_exception(type(err), err, err.__traceback__)))
            msg = "Có lỗi nội bộ xảy ra. Dữ liệu của bạn không bị ảnh hưởng; hãy thử lại."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException:
            pass


class TMNSBot(commands.Bot):
    services: Services

    def __init__(self, settings: Settings):
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default(), tree_cls=TMNSTree)
        self.settings = settings

    async def setup_hook(self) -> None:
        self.services = await build_services(self.settings)
        log.info("Đã nạp %d thế giới: %s", len(self.services.registry.all()), ", ".join(self.services.registry.keys()))
        log.info("AI providers: %s", ", ".join(f"{s['name']}{'(mock)' if s['mock'] else ''}" for s in self.services.ai.status()))
        try:
            from ui.icons import sync_icons
            await sync_icons(self)
        except Exception as e:  # emoji chỉ là trang trí
            log.warning("Bỏ qua emoji pixel: %s", e)
        for name in COGS:
            await self.load_extension(f"cogs.{name}")
        if self.settings.dev_guild_id:
            g = discord.Object(self.settings.dev_guild_id)
            self.tree.copy_global_to(guild=g)
            await self.tree.sync(guild=g)
        else:
            await self.tree.sync()

    async def on_ready(self) -> None:
        log.info("Đăng nhập: %s (%s)", self.user, self.user.id if self.user else "?")

    async def close(self) -> None:
        await super().close()
        if getattr(self, "services", None):
            await self.services.close()
