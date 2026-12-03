"""Cấu hình toàn hệ thống – đọc từ biến môi trường (.env).

v3: `.env` được nạp bằng `envfile` (tự tạo/bổ sung khi khởi động); giá trị trống được coi như chưa đặt;
tự bỏ khoảng trắng và dấu ngoặc kép thừa (hay gặp khi dán biến vào panel host).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import envfile

VERSION = "3.0.0"


def _env(name: str, default: str = "") -> str:
    """Giá trị biến môi trường đã làm sạch; trống/không có → default."""
    v = envfile.unquote(os.environ.get(name, ""))
    return v if v else default


def _csv(name: str) -> list[str]:
    return [p.strip() for p in _env(name).split(",") if p.strip()]


def _keys(name: str) -> list[str]:
    """Danh sách API key: cho phép phân tách bằng dấu phẩy, chấm phẩy, khoảng trắng hoặc xuống dòng."""
    return [p for p in re.split(r"[,;\s]+", _env(name)) if p]


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _model(name: str) -> str:
    """Bỏ tiền tố 'models/' nếu người dùng dán nguyên tên từ tài liệu Google (URL gọi API tự thêm /models/)."""
    return name[len("models/"):] if name.startswith("models/") else name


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
    # gemini-2.0-flash đã ngừng phục vụ → v3 mặc định gemini-3.6-flash (giá USD/1M token chỉ là ước tính để thống kê chi phí)
    "gemini": ("gemini", "https://generativelanguage.googleapis.com/v1beta", envfile.DEFAULT_GEMINI_MODEL, 0.10, 0.40),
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
        keys = tuple(dict.fromkeys(_keys(f"{up}_API_KEYS") + _keys(f"{up}_API_KEY")))  # nhận cả GEMINI_API_KEY (số ít)
        base = _env(f"{up}_BASE_URL", base)
        model = _model(_env(f"{up}_MODEL", model))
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
        envfile.load_env()  # đảm bảo .env đã vào os.environ dù gọi từ script nào
        providers = _load_providers()
        allow_mock_env = _env("AI_ALLOW_MOCK").lower()
        allow_mock = (not providers) if allow_mock_env == "" else allow_mock_env in ("1", "true", "yes")
        role_map: dict[str, str] = {}
        for pair in _csv("AI_ROLE_PROVIDER"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                role_map[k.strip()] = v.strip()
        dev = _env("DEV_GUILD_ID")
        return Settings(
            discord_token=_env("DISCORD_TOKEN"),
            database_url=_env("DATABASE_URL", "sqlite:///data/tmns.db"),
            redis_url=_env("REDIS_URL") or None,
            admin_ids=frozenset(int(x) for x in _csv("ADMIN_IDS") if x.isdigit()),
            dev_guild_id=int(dev) if dev.isdigit() else None,
            log_level=_env("LOG_LEVEL", "INFO").upper(),
            providers=providers,
            role_provider=role_map,
            allow_mock_ai=allow_mock,
            starter_linh_thach=_int("STARTER_LINH_THACH", 1000),
            min_turns_for_reward=_int("MIN_TURNS_FOR_REWARD", 10),
            daily_reward_cap=_int("DAILY_REWARD_CAP", 20_000),
            db_restore_url=_env("DB_RESTORE_URL") or None,
            db_restore_mode="always" if _env("DB_RESTORE_MODE").lower() == "always" else "missing",
        )
