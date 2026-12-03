"""Embed dùng chung – nội dung hiển thị lấy từ World Profile/Adapter, không viết lại UI theo từng thế giới."""
from __future__ import annotations

import discord

from economy.currency import format_linh_thach
from economy.pricing import DIFFICULTIES
from ui.icons import icon, world_icon

GOLD, JADE, RED, GREY = 0xC9A227, 0x2E8B6E, 0xB03A2E, 0x5D6D7E


def cut(s: str | None, n: int) -> str:
    s = s or ""
    return s if len(s) <= n else s[: n - 1] + "…"


def scene_embed(world_name: str, char_name: str, narrative: str, choices: list[dict], age_text: str, calendar: str,
                notes: list[str] | None = None, world_notes: list[str] | None = None, spent: str | None = None) -> discord.Embed:
    e = discord.Embed(title=f"{icon('nhan_sinh')} {world_name} · {char_name}", description=cut(narrative, 3800), color=GOLD)
    if notes:
        e.add_field(name=f"{icon('dot_pha')} Biến đổi", value=cut("\n".join(f"• {n}" for n in notes), 1000), inline=False)
    if world_notes:
        e.add_field(name=f"{icon('bien_co')} Thế giới chuyển động", value=cut("\n".join(f"• {n}" for n in world_notes), 1000), inline=False)
    if choices:
        e.add_field(name="Lựa chọn", value=cut("\n".join(f"**{i + 1}.** {c['text']}" + (f"\n    *{c['hint']}*" if c.get("hint") else "") for i, c in enumerate(choices)), 1024), inline=False)
    e.set_footer(text=f"{age_text} · {calendar}" + (f" · hành động tốn {spent}" if spent else ""))
    return e


def status_embed(ch, adapter, profile, life, age_text: str, calendar: str, relations: list[dict]) -> discord.Embed:
    race = profile.race(ch.race)
    e = discord.Embed(title=f"{world_icon(profile.key)} {ch.name} · {profile.name}", color=JADE,
                      description=f"{race.name if race else ch.race} · {ch.gender} · {age_text} (thọ nguyên tối đa ≈ {ch.lifespan_years} năm)")
    for name, val in adapter.status_fields(ch):
        e.add_field(name=name, value=cut(val, 1024), inline=False)
    if profile.power_system:
        e.add_field(name="Tiến độ", value=f"{ch.progress:.0f}/100", inline=True)
    e.add_field(name=f"{icon('tai_san')} Tài sản", value=cut(adapter.format_wealth(ch.wealth), 1024), inline=True)
    e.add_field(name=f"{icon('ban_do')} Nơi ở", value=ch.location or "—", inline=True)
    if ch.profession:
        pr = next((x.name for x in profile.professions if x.key == ch.profession), ch.profession)
        e.add_field(name="Nghề", value=pr, inline=True)
    traits = [t["name"] for t in ch.traits if t["kind"] in ("talent", "flaw", "linh_can", "element", "physique", "bloodline")]
    if traits:
        e.add_field(name="Thiên phú & đặc tính", value=cut(", ".join(traits), 1024), inline=False)
    if ch.techniques:
        e.add_field(name=f"{icon('tang_kinh_cac')} Công pháp · Kỹ năng", value=cut("\n".join(f"• {t['name']} ({t['grade_name']})" for t in ch.techniques[:12]), 1024), inline=False)
    if ch.inventory:
        e.add_field(name=f"{icon('van_bao_cac')} Hành trang", value=cut("\n".join(f"• {i['name']} ×{i['quantity']}" for i in ch.inventory[:12]), 1024), inline=False)
    if relations:
        e.add_field(name=f"{icon('npc')} Quan hệ", value=cut("\n".join(f"• {r['name']} ({r['relation']}) {r['affinity']:+d}" for r in relations[:8]), 1024), inline=False)
    e.set_footer(text=f"{calendar} · {life['turns']} lượt · độ khó {DIFFICULTIES[life['difficulty']].name}")
    return e


def creation_embed(pv, profile, adapter, balance: int, held: int) -> discord.Embed:
    from character.generator import NewLife
    from character.models import BASE_STATS
    nl = NewLife.from_dict(pv.newlife)
    ch = nl.character
    race = profile.race(ch["race"])
    ident = next(i for i in profile.identities if i.key == ch["identity"])
    e = discord.Embed(title=f"{world_icon(profile.key)} Khởi tạo nhân sinh · {profile.name} ({profile.han_name})", color=GOLD,
                      description=f"**{ch['name']}** · {race.name} · {ident.name}\n{nl.era} · bắt đầu từ {nl.start_age_years} tuổi · {ch['location']}\n\n{nl.family_text}")
    names = profile.all_stats()
    e.add_field(name="Chỉ số", value=" · ".join(f"{names[k]} {v}" for k, v in ch["stats"].items() if k in names), inline=False)
    e.add_field(name="Thiên phú", value=cut(", ".join(t["name"] for t in ch["traits"] if t["kind"] != "personality") or "—", 1024), inline=False)
    pers = next((t["name"] for t in ch["traits"] if t["kind"] == "personality"), "—")
    e.add_field(name="Tính cách", value=pers, inline=True)
    e.add_field(name="Tài sản khởi đầu", value=adapter.format_wealth(ch["wealth"]), inline=True)
    if pv.carry:
        e.add_field(name="Truyền thừa mang theo", value=cut("\n".join(f"• {c['name']} – {c['label']}" for c in pv.carry), 1024), inline=False)
    if pv.warnings:
        e.add_field(name="Lưu ý", value=cut("\n".join(pv.warnings), 1024), inline=False)
    d = DIFFICULTIES[pv.difficulty]
    avail = balance - held
    ok = "✅" if avail >= pv.cost else "❌ không đủ"
    e.add_field(name=f"{icon('linh_thach')} Chi phí Linh Thạch Ngoại Giới", value=f"**{pv.cost:,}** Hạ phẩm ({ok})\nKhả dụng: {format_linh_thach(avail)}", inline=False)
    e.set_footer(text=f"Độ khó {d.name} · Chỉ trừ Linh Thạch khi nhân sinh được khởi tạo thành công")
    return e


def final_embed(f: dict, char_name: str) -> discord.Embed:
    e = discord.Embed(title=f"{icon('luan_hoi')} Kết cục: {f['ending']}", description=f["summary"], color=RED if f["ending"] in ("Thất bại", "Tai nạn", "Tử vong do biến cố") else GOLD)
    if f.get("cause"):
        e.add_field(name="Nguyên nhân", value=f["cause"], inline=True)
    e.add_field(name=f"{icon('linh_thach')} Thưởng Linh Thạch", value=f"+{f['reward']:,} Hạ phẩm" + (f"\n*{f['reward_reason']}*" if f.get("reward_reason") else ""), inline=True)
    if f["achievements"]:
        from achievements.service import ACHIEVEMENTS
        e.add_field(name="Thành tựu mới", value="\n".join(f"🏆 **{ACHIEVEMENTS[k].name}** (+{ACHIEVEMENTS[k].reward:,})" for k in f["achievements"]), inline=False)
    ex = f["extraction"]
    if f["eligible"]:
        txt = f"Có thể thu hồi: **{ex['available']}** · Thất lạc: {ex['unrecoverable']} · Đã hủy: {ex['destroyed']}\nDùng `/disan thuhoi` để đưa về Ngoại Giới."
    else:
        txt = "Nhân sinh quá ngắn, chưa đủ thành tựu để lưu lại di sản."
    e.add_field(name=f"{icon('di_san')} Di sản", value=txt + ("\n" + "\n".join(ex["notes"][:3]) if ex["notes"] else ""), inline=False)
    e.set_footer(text=f"Sống {f['age']} năm · {f['turns']} lượt · /nhansinh batdau để luân hồi")
    return e


def asset_line(a: dict) -> str:
    g = a.get("grade_name") or f"phẩm {a['grade']}"
    flag = {"carried": " 🧳", "lost": " ✖", "destroyed": " ✖"}.get(a["status"], "")
    return f"**{a['name']}** · {g} · *{a['world_key']}*{flag}" + (f" ×{a['quantity']}" if a.get("quantity", 1) > 1 else "")
