"""Cấu hình toàn hệ thống – đọc từ biến môi trường (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # python-dotenv là tuỳ chọn
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


def _csv(name: str) -> list[str]:
    return [p.strip() for p in os.environ.get(name, "").split(",") if p.strip()]


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    kind: str  # "openai" | "gemini"  (openai = OpenAI-compatible)
    base_url: str
    model: str
    api_keys: tuple[str, ...]
    rpm: int = 60
    max_retries: int = 2
    timeout: float = 60.0
    price_in: float = 0.0  # USD / 1M token
    price_out: float = 0.0


_DEFAULTS = {
    "openai": ("openai", "https://api.openai.com/v1", "gpt-4o-mini", 0.15, 0.60),
    "deepseek": ("openai", "https://api.deepseek.com/v1", "deepseek-chat", 0.27, 1.10),
    "gemini": ("gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini-2.0-flash", 0.10, 0.40),
    "custom": ("openai", "", "", 0.0, 0.0),
}


def _load_providers() -> tuple[ProviderConfig, ...]:
    order = _csv("AI_PROVIDERS") or ["openai", "gemini", "deepseek", "custom"]
    out: list[ProviderConfig] = []
    for name in order:
        if name not in _DEFAULTS:
            continue
        kind, base, model, pin, pout = _DEFAULTS[name]
        up = name.upper()
        keys = tuple(_csv(f"{up}_API_KEYS"))
        base = os.environ.get(f"{up}_BASE_URL", base)
        model = os.environ.get(f"{up}_MODEL", model)
        if not keys or not base or not model:
            continue
        out.append(ProviderConfig(name, kind, base.rstrip("/"), model, keys, price_in=pin, price_out=pout))
    return tuple(out)


@dataclass(frozen=True)
class Settings:
    discord_token: str
    database_url: str
    redis_url: str | None
    admin_ids: frozenset[int]
    dev_guild_id: int | None
    log_level: str
    providers: tuple[ProviderConfig, ...]
    role_provider: dict[str, str] = field(default_factory=dict)
    allow_mock_ai: bool = True
    starter_linh_thach: int = 1000
    min_turns_for_reward: int = 10
    daily_reward_cap: int = 20_000
    db_restore_url: str | None = None  # link tải DB lúc khởi động (Google Drive / GitHub / link trực tiếp)
    db_restore_mode: str = "missing"   # missing = chỉ tải khi chưa có file DB; always = ghi đè MỖI lần khởi động (cẩn thận)

    @staticmethod
    def load() -> "Settings":
        providers = _load_providers()
        allow_mock_env = os.environ.get("AI_ALLOW_MOCK", "").strip().lower()
        allow_mock = (not providers) if allow_mock_env == "" else allow_mock_env in ("1", "true", "yes")
        role_map: dict[str, str] = {}
        for pair in _csv("AI_ROLE_PROVIDER"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                role_map[k.strip()] = v.strip()
        dev = os.environ.get("DEV_GUILD_ID", "").strip()
        return Settings(
            discord_token=os.environ.get("DISCORD_TOKEN", ""),
            database_url=os.environ.get("DATABASE_URL") or "sqlite:///data/tmns.db",
            redis_url=os.environ.get("REDIS_URL") or None,
            admin_ids=frozenset(int(x) for x in _csv("ADMIN_IDS") if x.isdigit()),
            dev_guild_id=int(dev) if dev.isdigit() else None,
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            providers=providers,
            role_provider=role_map,
            allow_mock_ai=allow_mock,
            starter_linh_thach=_int("STARTER_LINH_THACH", 1000),
            min_turns_for_reward=_int("MIN_TURNS_FOR_REWARD", 10),
            daily_reward_cap=_int("DAILY_REWARD_CAP", 20_000),
            db_restore_url=os.environ.get("DB_RESTORE_URL", "").strip() or None,
            db_restore_mode="always" if os.environ.get("DB_RESTORE_MODE", "").strip().lower() == "always" else "missing",
        )
