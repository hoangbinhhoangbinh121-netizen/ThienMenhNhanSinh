"""Thiên Mệnh Nhân Sinh (天命人生) – điểm khởi động."""
import logging
import sys

from bot.core import TMNSBot
from config import Settings


def main() -> None:
    st = Settings.load()
    logging.basicConfig(level=st.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not st.discord_token:
        sys.exit("Thiếu DISCORD_TOKEN trong .env")
    TMNSBot(st).run(st.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
