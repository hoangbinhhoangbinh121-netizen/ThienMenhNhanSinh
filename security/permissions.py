from __future__ import annotations

import discord


def is_admin(user: discord.abc.User, admin_ids: frozenset[int]) -> bool:
    if user.id in admin_ids:
        return True
    perms = getattr(user, "guild_permissions", None)
    return bool(perms and perms.administrator and not admin_ids)  # nếu chưa cấu hình ADMIN_IDS: admin server được dùng
