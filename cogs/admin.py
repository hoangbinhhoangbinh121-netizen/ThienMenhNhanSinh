from __future__ import annotations

import asyncio
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import svc, world_autocomplete
from economy.currency import format_linh_thach, parse_amount
from economy.wallet import WalletError
from inheritance.library import KIND_TABLE
from security.permissions import is_admin
from simulation.engine import SimulationError
from ui import embeds
from ui.icons import icon
from worlds.shared.item_ids import slugify


def admin_only():
    async def pred(interaction: discord.Interaction) -> bool:
        return is_admin(interaction.user, svc(interaction).settings.admin_ids)
    return app_commands.check(pred)


class Admin(commands.GroupCog, group_name="admin", group_description="Quản trị Thiên Mệnh Nhân Sinh"):
    def __init__(self, bot):
        self.bot = bot

    # ── AI
    @app_commands.command(name="ai", description="Quản lý nhà cung cấp AI")
    @app_commands.choices(hanh_dong=[app_commands.Choice(name=n, value=v) for n, v in
                                     (("Trạng thái", "status"), ("Kiểm tra sức khoẻ", "health"), ("Đặt làm ưu tiên", "primary"), ("Bật", "enable"), ("Tắt", "disable"))])
    @admin_only()
    async def ai(self, interaction: discord.Interaction, hanh_dong: str = "status", provider: str | None = None):
        s = svc(interaction)
        await interaction.response.defer(ephemeral=True)
        if hanh_dong == "health":
            res = await s.ai.health_check()
            txt = "\n".join(f"{'🟢' if r['ok'] else '🔴'} **{k}** – " + (f"{r['latency_ms']} ms" if r["ok"] else r["error"]) for k, r in res.items())
        else:
            if hanh_dong in ("primary", "enable", "disable"):
                if not provider or not (s.ai.set_primary(provider) if hanh_dong == "primary" else s.ai.set_enabled(provider, hanh_dong == "enable")):
                    raise SimulationError("Provider không tồn tại.")
            txt = "\n".join(f"{'🟢' if p['enabled'] else '⚫'} **{p['name']}** `{p['model']}` · breaker {p['breaker']} · key {p['keys_healthy']}/{p['keys_total']} · "
                            f"{p['calls']} gọi · {p['prompt_tokens'] + p['completion_tokens']:,} token · ${p['cost_usd']:.4f}" for p in s.ai.status())
        await interaction.followup.send(embed=discord.Embed(title=f"{icon('ai')} AI Providers", description=txt, color=embeds.GREY), ephemeral=True)

    # ── World
    @app_commands.command(name="world", description="Bật/tắt thế giới")
    @app_commands.choices(hanh_dong=[app_commands.Choice(name="Danh sách", value="list"), app_commands.Choice(name="Bật", value="on"), app_commands.Choice(name="Tắt", value="off")])
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    @admin_only()
    async def world(self, interaction: discord.Interaction, hanh_dong: str = "list", the_gioi: str | None = None):
        s = svc(interaction)
        if hanh_dong in ("on", "off"):
            if not the_gioi or not s.registry.has(the_gioi):
                raise SimulationError("Chọn thế giới.")
            await s.db.execute("UPDATE worlds SET enabled=$2 WHERE world_key=$1", the_gioi, hanh_dong == "on")
        rows = await s.db.fetch("SELECT world_key, name, enabled, current_version FROM worlds ORDER BY world_id")
        await interaction.response.send_message("\n".join(f"{'🟢' if r['enabled'] else '⚫'} `{r['world_key']}` {r['name']} v{r['current_version']}" for r in rows), ephemeral=True)

    # ── Economy
    @app_commands.command(name="economy", description="Linh Thạch: cấp/thu hồi/đặt giá")
    @app_commands.choices(hanh_dong=[app_commands.Choice(name="Cấp", value="grant"), app_commands.Choice(name="Thu hồi", value="revoke"),
                                     app_commands.Choice(name="Đặt giá thế giới", value="setcost"), app_commands.Choice(name="Xem số dư", value="balance")])
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    @admin_only()
    async def economy(self, interaction: discord.Interaction, hanh_dong: str, nguoi_choi: discord.User | None = None, so_luong: str | None = None,
                      the_gioi: str | None = None, ly_do: str = "quản trị"):
        s = svc(interaction)
        if hanh_dong == "setcost":
            if not the_gioi or not so_luong:
                raise SimulationError("Cần the_gioi và so_luong.")
            s.pricing.set_override(the_gioi, parse_amount(so_luong))
            await s.db.execute("""INSERT INTO config_overrides(key, value, updated_by) VALUES('world_costs',$1,$2)
                                  ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_by=EXCLUDED.updated_by, updated_at=now()""", s.pricing.overrides, interaction.user.id)
            return await interaction.response.send_message(f"Đã đặt giá **{the_gioi}** = {s.pricing.base_cost(the_gioi):,} Hạ phẩm.", ephemeral=True)
        if nguoi_choi is None:
            raise SimulationError("Cần chọn người chơi.")
        await s.wallet.ensure_user(nguoi_choi.id)
        if hanh_dong == "balance":
            bal, held = await s.wallet.balance(nguoi_choi.id)
            return await interaction.response.send_message(f"{nguoi_choi}: {format_linh_thach(bal)} (giữ chỗ {held:,})", ephemeral=True)
        try:
            amt = parse_amount(so_luong or "")
        except ValueError as e:
            raise SimulationError(str(e)) from None
        delta = amt if hanh_dong == "grant" else -amt
        try:
            tx = await s.wallet.admin_adjust(nguoi_choi.id, delta, idem_key=f"admin:{uuid.uuid4().hex}", reason=f"{ly_do} (bởi {interaction.user.id})")
        except WalletError as e:
            raise SimulationError(str(e)) from None
        await interaction.response.send_message(f"Đã {'cấp' if delta > 0 else 'thu hồi'} {format_linh_thach(amt)} cho {nguoi_choi}. (tx #{tx.tx_id})", ephemeral=True)

    # ── Item / Technique: cấp tài sản vào kho Ngoại Giới
    async def _grant(self, interaction, kind: str, nguoi_choi, the_gioi, ten, pham_cap, so_luong=1):
        s = svc(interaction)
        p = s.registry.get(the_gioi).profile if s.registry.has(the_gioi) else None
        if p is None:
            raise SimulationError("Thế giới không tồn tại.")
        await s.wallet.ensure_user(nguoi_choi.id)
        grades = p.item_grades if kind == "item" else p.tech_grades
        g = max(0, min(len(grades) - 1, pham_cap))
        async with s.db.transaction() as conn:
            uid = await s.library.insert(conn, nguoi_choi.id, KIND_TABLE[kind], {
                "asset_key": p.item_id(("adm_" + slugify(ten))[:70]), "name": ten, "world_key": p.key, "family": p.power_family, "kind": kind,
                "category": None, "grade": g, "max_grade": len(grades) - 1, "grade_name": grades[g], "quantity": so_luong,
                "payload": {"granted_by": interaction.user.id}})
        await interaction.response.send_message(f"Đã cấp **{ten}** ({grades[g]}) cho {nguoi_choi}. `{uid}`", ephemeral=True)

    @app_commands.command(name="item", description="Cấp vật phẩm vào Vạn Bảo Các")
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    @admin_only()
    async def item(self, interaction: discord.Interaction, nguoi_choi: discord.User, the_gioi: str, ten: str, pham_cap: int = 0, so_luong: int = 1):
        await self._grant(interaction, "item", nguoi_choi, the_gioi, ten, pham_cap, max(1, so_luong))

    @app_commands.command(name="technique", description="Cấp công pháp/kỹ năng vào Tàng Kinh Các")
    @app_commands.choices(loai=[app_commands.Choice(name="Công pháp", value="cong_phap"), app_commands.Choice(name="Thần thông", value="than_thong"),
                                app_commands.Choice(name="Kỹ năng", value="ky_nang"), app_commands.Choice(name="Tri thức", value="tri_thuc")])
    @app_commands.autocomplete(the_gioi=world_autocomplete)
    @admin_only()
    async def technique(self, interaction: discord.Interaction, nguoi_choi: discord.User, the_gioi: str, ten: str, loai: str = "cong_phap", pham_cap: int = 0):
        await self._grant(interaction, loai, nguoi_choi, the_gioi, ten, pham_cap)

    # ── Event / Simulation
    @app_commands.command(name="event", description="Kích hoạt biến cố thế giới trong nhân sinh của một người chơi")
    @admin_only()
    async def event(self, interaction: discord.Interaction, nguoi_choi: discord.User, tieu_de: str):
        s = svc(interaction)
        life = await s.engine.active_lifetime(nguoi_choi.id)
        if not life:
            raise SimulationError("Người chơi không có nhân sinh đang diễn ra.")
        await s.db.execute("INSERT INTO simulation_events(lifetime_id, game_seconds, scope, kind, title, payload) VALUES($1,$2,'world','admin',$3,$4)",
                           life["lifetime_id"], life["current_seconds"], tieu_de[:100], {"by": interaction.user.id})
        await interaction.response.send_message("Đã ghi biến cố; AI sẽ thấy nó ở lượt kế tiếp.", ephemeral=True)

    @app_commands.command(name="simulation", description="Kiểm tra / cưỡng chế kết thúc nhân sinh của người chơi")
    @app_commands.choices(hanh_dong=[app_commands.Choice(name="Kiểm tra", value="inspect"), app_commands.Choice(name="Kết thúc", value="end")])
    @admin_only()
    async def simulation(self, interaction: discord.Interaction, nguoi_choi: discord.User, hanh_dong: str = "inspect"):
        s = svc(interaction)
        life = await s.engine.active_lifetime(nguoi_choi.id)
        if not life:
            raise SimulationError("Người chơi không có nhân sinh đang diễn ra.")
        if hanh_dong == "end":
            f = await s.engine.end_lifetime(nguoi_choi.id)
            return await interaction.response.send_message(f"Đã kết thúc: {f['summary']}", ephemeral=True)
        acts = await s.db.fetchval("SELECT count(*) FROM simulation_actions WHERE lifetime_id=$1", life["lifetime_id"])
        await interaction.response.send_message(
            f"`{life['lifetime_id']}` · {life['world_name']} · độ khó {life['difficulty']} · {life['turns']} lượt · {s.time.format_age(life['current_seconds'])} · {acts} hành động ghi nhận", ephemeral=True)

    @app_commands.command(name="backup", description="Sao lưu PostgreSQL (pg_dump)")
    @admin_only()
    async def backup(self, interaction: discord.Interaction):
        s = svc(interaction)
        if not shutil.which("pg_dump"):
            raise SimulationError("Máy chủ chưa cài pg_dump.")
        await interaction.response.defer(ephemeral=True)
        Path("backups").mkdir(exist_ok=True)
        path = Path("backups") / f"tmns_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.sql.gz"
        proc = await asyncio.create_subprocess_shell(f'pg_dump --no-owner "{s.settings.database_url}" | gzip > "{path}"', stderr=asyncio.subprocess.PIPE)
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise SimulationError("pg_dump thất bại: " + err.decode()[:200])
        size = path.stat().st_size
        if size < 8_000_000:
            await interaction.followup.send(f"{icon('sao_luu')} Sao lưu xong ({size // 1024} KB).", file=discord.File(path), ephemeral=True)
        else:
            await interaction.followup.send(f"Sao lưu xong, file lớn nên lưu trên máy chủ: `{path}`", ephemeral=True)

    @app_commands.command(name="statistics", description="Thống kê hệ thống")
    @admin_only()
    async def statistics(self, interaction: discord.Interaction):
        s = svc(interaction)
        q = lambda sql: s.db.fetchval(sql)  # noqa: E731
        e = discord.Embed(title=f"{icon('thong_ke')} Thống kê", color=embeds.GREY)
        e.add_field(name="Người chơi", value=str(await q("SELECT count(*) FROM users")))
        e.add_field(name="Nhân sinh đang diễn ra", value=str(await q("SELECT count(*) FROM lifetimes WHERE status='active'")))
        e.add_field(name="Nhân sinh đã kết thúc", value=str(await q("SELECT count(*) FROM lifetimes WHERE status='ended'")))
        e.add_field(name="Linh Thạch đang lưu hành", value=f"{await q('SELECT COALESCE(sum(balance),0) FROM player_wallets'):,}")
        e.add_field(name="Giao dịch chờ", value=str(await q("SELECT count(*) FROM wallet_transactions WHERE status='pending'")))
        n_ai = await q("SELECT count(*) FROM ai_usage_logs WHERE created_at > now() - interval '1 day'")
        e.add_field(name="AI 24h", value=f"{n_ai} lượt gọi")
        await interaction.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Admin(bot))
