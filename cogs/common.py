from __future__ import annotations

import discord
from discord import app_commands

from bot.services import Services
from economy.pricing import DIFFICULTIES


def svc(interaction: discord.Interaction) -> Services:
    return interaction.client.services  # type: ignore[attr-defined]


async def world_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    s, cur = svc(interaction), current.lower()
    return [app_commands.Choice(name=f"{w.profile.name} ({s.pricing.base_cost(w.profile.key):,} LT)", value=w.profile.key)
            for w in s.registry.all() if cur in w.profile.name.lower() or cur in w.profile.key][:25]


def _world_from_ns(interaction: discord.Interaction):
    key = getattr(interaction.namespace, "the_gioi", None) or getattr(interaction.namespace, "world", None)
    s = svc(interaction)
    return s.registry.get(key).profile if key and s.registry.has(key) else None


async def era_autocomplete(interaction: discord.Interaction, current: str):
    p = _world_from_ns(interaction)
    return [app_commands.Choice(name=e, value=e) for e in (p.eras if p else ()) if current.lower() in e.lower()][:25]


async def race_autocomplete(interaction: discord.Interaction, current: str):
    p = _world_from_ns(interaction)
    return [app_commands.Choice(name=r.name, value=r.key) for r in (p.races if p else ()) if current.lower() in r.name.lower()][:25]


async def identity_autocomplete(interaction: discord.Interaction, current: str):
    p = _world_from_ns(interaction)
    return [app_commands.Choice(name=i.name, value=i.key) for i in (p.identities if p else ()) if current.lower() in i.name.lower()][:25]


DIFFICULTY_CHOICES = [app_commands.Choice(name=f"{d.name} (x{d.cost_mult:g} chi phí)", value=d.key) for d in DIFFICULTIES.values()]


def paged(items: list[str], page: int, per: int = 10) -> tuple[str, int]:
    pages = max(1, -(-len(items) // per))
    page = max(1, min(page, pages))
    chunk = items[(page - 1) * per: page * per]
    return "\n".join(chunk) if chunk else "*(trống)*", pages
