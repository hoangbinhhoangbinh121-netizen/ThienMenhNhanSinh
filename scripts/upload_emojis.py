"""Tải thủ công bộ emoji lên làm Application Emojis của bot (bot cũng tự làm việc này khi khởi động).
Chạy:  python scripts/upload_emojis.py        (đọc DISCORD_TOKEN từ .env)"""
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

API = "https://discord.com/api/v10"


async def main() -> None:
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        sys.exit("Thiếu DISCORD_TOKEN")
    manifest = json.loads((ROOT / "assets/emojis/manifest.json").read_text(encoding="utf-8"))
    h = {"Authorization": f"Bot {token}"}
    async with aiohttp.ClientSession(headers=h) as s:
        app = await (await s.get(f"{API}/oauth2/applications/@me")).json()
        have = {e["name"] for e in (await (await s.get(f"{API}/applications/{app['id']}/emojis")).json()).get("items", [])}
        for m in manifest:
            if m["name"] in have:
                print("có sẵn ", m["name"])
                continue
            data = "data:image/png;base64," + base64.b64encode((ROOT / "assets/emojis" / m["file"]).read_bytes()).decode()
            r = await s.post(f"{API}/applications/{app['id']}/emojis", json={"name": m["name"], "image": data})
            print("tải lên" if r.status < 300 else f"LỖI {r.status}", m["name"])
            await asyncio.sleep(0.6)  # tránh rate limit


asyncio.run(main())
