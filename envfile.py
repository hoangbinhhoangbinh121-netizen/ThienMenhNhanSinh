"""v3 – Tự tạo / tự bổ sung file `.env` khi khởi động, rồi nạp vào biến môi trường.

* Chưa có `.env`  → tạo file mới chứa MỌI biến (Discord token, Gemini key/model, database, kinh tế…).
* Đã có `.env`    → chỉ THÊM những biến còn thiếu ở cuối file; không bao giờ sửa/xoá dòng người dùng đã viết.
* Không đọc giá trị bí mật từ biến môi trường của host rồi ghi ra file (token chỉ nằm nơi bạn tự đặt).
* Biến môi trường thật của host (tab Startup / Variables) luôn được ưu tiên hơn `.env`;
  biến trống ("") được coi như chưa đặt nên `.env` vẫn điền vào được.

Chạy `python envfile.py` để in mẫu `.env` đầy đủ (dùng để cập nhật `.env.example`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"


@dataclass(frozen=True)
class EnvVar:
    key: str
    default: str = ""
    comment: str = ""
    section: str = ""


_S_DISCORD = "Discord"
_S_DB = "Database / Cache"
_S_AI = "AI (thứ tự trong AI_PROVIDERS = thứ tự fallback)"
_S_ECO = "Kinh tế Ngoại Giới (đơn vị chuẩn = Hạ phẩm Linh Thạch)"
_S_MISC = "Khác"

SCHEMA: tuple[EnvVar, ...] = (
    # ── Discord ──
    EnvVar("DISCORD_TOKEN", "", "BẮT BUỘC. Developer Portal → Bot → Reset Token. Không chia sẻ, không đưa lên GitHub.", _S_DISCORD),
    EnvVar("ADMIN_IDS", "", "ID Discord của quản trị viên, phân tách bằng dấu phẩy (ví dụ: 1111,2222)", _S_DISCORD),
    EnvVar("DEV_GUILD_ID", "", "Đặt ID server để sync lệnh tức thì khi phát triển (bỏ trống = sync global, có thể mất ~1 giờ)", _S_DISCORD),
    # ── Database / Cache ──
    EnvVar("DATABASE_URL", "sqlite:///data/tmns.db",
           "Mặc định SQLite – một file duy nhất, KHÔNG cần máy chủ database (hợp với VibeHost / host nhỏ).\n"
           "sqlite:///data/tmns.db (tương đối)  |  sqlite:////home/container/data/tmns.db (tuyệt đối)\n"
           "PostgreSQL: postgresql://user:pass@host:5432/tmns (cần cài requirements-postgres.txt)", _S_DB),
    EnvVar("DB_RESTORE_URL", "", "(SQLite) Tự tải DB lúc khởi động từ link Google Drive / GitHub / Dropbox / link trực tiếp (.db, .db.gz, .zip)", _S_DB),
    EnvVar("DB_RESTORE_MODE", "missing", "missing = chỉ tải khi CHƯA có file DB;  always = ghi đè MỖI lần khởi động (cẩn thận!)", _S_DB),
    EnvVar("GITHUB_TOKEN", "", "Chỉ cần nếu DB nằm trong repo GitHub private (token chỉ cấp quyền đọc repo đó)", _S_DB),
    EnvVar("REDIS_URL", "", "Bỏ trống = cache bộ nhớ (đủ cho 1 tiến trình). Ví dụ: redis://localhost:6379/0", _S_DB),
    # ── AI ──
    EnvVar("AI_PROVIDERS", "openai,gemini,deepseek,custom", "Provider nào chưa có key sẽ tự bị bỏ qua. Thứ tự = thứ tự dự phòng.", _S_AI),
    EnvVar("GEMINI_API_KEYS", "", "Key Gemini lấy tại https://aistudio.google.com/apikey – nhiều key cách nhau dấu phẩy (xoay vòng khi hết hạn mức)", _S_AI),
    EnvVar("GEMINI_MODEL", DEFAULT_GEMINI_MODEL, "Tên model Gemini (xem danh sách tại https://ai.google.dev/gemini-api/docs/models). Model đã ngừng phục vụ sẽ báo lỗi 404.", _S_AI),
    EnvVar("OPENAI_API_KEYS", "", "", _S_AI),
    EnvVar("OPENAI_MODEL", "gpt-4o-mini", "", _S_AI),
    EnvVar("DEEPSEEK_API_KEYS", "", "", _S_AI),
    EnvVar("DEEPSEEK_MODEL", "deepseek-chat", "", _S_AI),
    EnvVar("CUSTOM_BASE_URL", "", "Provider tuỳ chỉnh (API tương thích OpenAI): URL gốc, key, model", _S_AI),
    EnvVar("CUSTOM_API_KEYS", "", "", _S_AI),
    EnvVar("CUSTOM_MODEL", "", "", _S_AI),
    EnvVar("AI_ROLE_PROVIDER", "", "Gán vai trò AI cho provider ưu tiên, ví dụ: narrative=gemini,npc=deepseek", _S_AI),
    EnvVar("AI_ALLOW_MOCK", "", "true = cho phép AI giả lập offline (dev). Bỏ trống = chỉ bật khi không có API key nào.", _S_AI),
    # ── Kinh tế ──
    EnvVar("STARTER_LINH_THACH", "1000", "", _S_ECO),
    EnvVar("MIN_TURNS_FOR_REWARD", "10", "", _S_ECO),
    EnvVar("DAILY_REWARD_CAP", "20000", "", _S_ECO),
    # ── Khác ──
    EnvVar("LOG_LEVEL", "INFO", "DEBUG | INFO | WARNING | ERROR", _S_MISC),
)

HEADER = (
    "# Thiên Mệnh Nhân Sinh – cấu hình (.env)\n"
    "# File này do bot TỰ TẠO khi khởi động lần đầu. Điền giá trị rồi Start lại bot.\n"
    "# Bot chỉ THÊM biến còn thiếu, không bao giờ sửa hoặc xoá dòng bạn đã viết.\n"
    "# Biến đặt ở tab Startup/Variables của host sẽ được ưu tiên hơn file này.\n"
    "# KHÔNG đưa file này lên GitHub (đã nằm trong .gitignore).\n"
)

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


# ───────────────────────── phân tích / dựng file ─────────────────────────
def unquote(value: str) -> str:
    v = (value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1].strip()
    return re.split(r"\s+#", v, maxsplit=1)[0].strip()


def parse_env(text: str) -> dict[str, str]:
    """Đọc nội dung .env → {KEY: giá trị}. Bỏ qua dòng trống/chú thích; hỗ trợ `export KEY=...`, ngoặc kép/đơn, CRLF."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            continue
        m = _LINE.match(raw)
        if m:
            out[m.group(1)] = unquote(m.group(2))
    return out


def render(entries: tuple[EnvVar, ...] | list[EnvVar]) -> str:
    out: list[str] = []
    last = None
    for v in entries:
        if v.section != last:
            out.append(f"\n# ── {v.section} " + "─" * max(3, 60 - len(v.section)) + "\n")
            last = v.section
        for ln in v.comment.splitlines():
            out.append(f"# {ln}\n")
        out.append(f"{v.key}={v.default}\n")
    return "".join(out)


def render_full() -> str:
    return HEADER + render(SCHEMA)


# ───────────────────────── tạo / bổ sung / nạp ─────────────────────────
@dataclass
class EnvReport:
    path: Path
    created: bool = False
    added: list[str] = field(default_factory=list)
    loaded: int = 0
    error: str | None = None

    def lines(self) -> list[tuple[str, str]]:
        """[(mức_log, nội_dung)] để main.py ghi log sau khi logging đã cấu hình."""
        out: list[tuple[str, str]] = []
        if self.error:
            out.append(("warning", f"Không ghi được {self.path.name} ({self.error}). Hãy đặt biến ở tab Startup/Variables của host."))
        elif self.created:
            out.append(("info", f"Đã tạo {self.path.name} mới với {len(self.added)} biến – hãy mở file và điền DISCORD_TOKEN, GEMINI_API_KEYS."))
        elif self.added:
            out.append(("info", f"Đã tự thêm {len(self.added)} biến còn thiếu vào {self.path.name}: {', '.join(self.added)}"))
        return out


def ensure_env_file(path: Path = ENV_PATH) -> EnvReport:
    """Tạo `.env` nếu chưa có; nếu có rồi thì chỉ thêm biến thiếu vào cuối file. Không bao giờ ném lỗi I/O."""
    rep = EnvReport(path=Path(path))
    try:
        if rep.path.exists():
            text = rep.path.read_text(encoding="utf-8-sig", errors="replace")
            have = parse_env(text)
            missing = [v for v in SCHEMA if v.key not in have]
            if missing:
                block = "\n# ═══ v3: bot tự thêm các biến còn thiếu khi khởi động – điền giá trị rồi Start lại ═══" + render(missing)
                with rep.path.open("a", encoding="utf-8", newline="\n") as f:
                    if text and not text.endswith("\n"):
                        f.write("\n")
                    f.write(block)
                rep.added = [v.key for v in missing]
        else:
            rep.path.parent.mkdir(parents=True, exist_ok=True)
            rep.path.write_text(render_full(), encoding="utf-8", newline="\n")
            rep.created = True
            rep.added = [v.key for v in SCHEMA]
            try:
                os.chmod(rep.path, 0o600)  # file chứa token → chỉ chủ sở hữu đọc được (best-effort)
            except OSError:
                pass
    except OSError as e:
        rep.error = f"{type(e).__name__}: {e}"
    return rep


def load_env(path: Path = ENV_PATH) -> int:
    """Nạp `.env` vào os.environ. Không ghi đè biến host đã có giá trị; biến host rỗng được điền bằng giá trị trong .env."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return 0
    n = 0
    for k, v in parse_env(text).items():
        if v and not os.environ.get(k, "").strip():
            os.environ[k] = v
            n += 1
    return n


def bootstrap(path: Path = ENV_PATH) -> EnvReport:
    """Gọi MỘT lần ở đầu main.py: đảm bảo .env đầy đủ rồi nạp vào môi trường."""
    rep = ensure_env_file(path)
    rep.loaded = load_env(rep.path)
    return rep


if __name__ == "__main__":
    sys.stdout.write(render_full())
