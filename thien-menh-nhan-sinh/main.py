"""Thiên Mệnh Nhân Sinh (天命人生) – điểm khởi động (v3)."""
import logging
import sys

import envfile

# v3: tạo/bổ sung .env (DISCORD_TOKEN, GEMINI_API_KEYS, GEMINI_MODEL, …) TRƯỚC khi nạp cấu hình
ENV_REPORT = envfile.bootstrap()

from bot.core import TMNSBot  # noqa: E402
from config import VERSION, Settings  # noqa: E402


def _db_label(url: str) -> str:
    from database.sqlite_db import sqlite_path_from_url

    if sqlite_path_from_url(url) is not None:
        return "SQLite"
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        return "SQLite (DATABASE_URL là PostgreSQL nhưng chưa cài asyncpg → tự dùng data/tmns.db)"
    return "PostgreSQL"


def _summary(st: Settings) -> str:
    ai = ", ".join(f"{p.name}({p.model}, {len(p.api_keys)} key)" for p in st.providers) or "chưa có key → AI giả lập"
    return f"DB={_db_label(st.database_url)} | AI={ai} | Redis={'có' if st.redis_url else 'không (cache bộ nhớ)'} | Admin={len(st.admin_ids)}"


def main() -> None:
    st = Settings.load()
    logging.basicConfig(level=st.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("tmns")
    log.info("Thiên Mệnh Nhân Sinh v%s", VERSION)
    for level, msg in ENV_REPORT.lines():
        getattr(log, level)(msg)
    log.info("Cấu hình: %s", _summary(st))
    if not st.discord_token:
        log.error("Thiếu DISCORD_TOKEN. Cách 1: mở file %s (tab Files) → điền DISCORD_TOKEN=<token bot> rồi Start lại. "
                  "Cách 2: thêm biến DISCORD_TOKEN ở tab Startup/Variables của host.", ENV_REPORT.path.name)
        sys.exit(1)
    if not st.providers:
        log.warning("Chưa có API key AI (vd GEMINI_API_KEYS trong .env) → bot đang dùng AI giả lập, nội dung truyện sẽ rất đơn giản.")
    TMNSBot(st).run(st.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
