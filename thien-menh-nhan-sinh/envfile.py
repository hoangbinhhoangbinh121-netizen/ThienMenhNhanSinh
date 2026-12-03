"""v3 – Tự tạo / tự bổ sung file `.env` khi khởi động, rồi nạp vào biến môi trường.

* Chưa có `.env`  → tạo file mới chỉ gồm các dòng KEY=giá_trị (không có mô tả/chú thích).
* Đã có `.env`    → chỉ THÊM những biến còn thiếu ở cuối file; không bao giờ sửa/xoá dòng người dùng đã viết.
* Không đọc giá trị bí mật từ biến môi trường của host rồi ghi ra file.
* Biến môi trường thật của host (tab Startup/Variables) luôn được ưu tiên hơn `.env`;
  biến trống ("") được coi như chưa đặt nên `.env` vẫn điền vào được.

Ý nghĩa từng biến: xem bảng trong README.md. `python envfile.py` in nội dung `.env` mẫu.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

# Nhiều model cách nhau dấu phẩy = danh sách dự phòng: model đầu bị 404 (không tồn tại/đã ngừng) thì thử model kế tiếp.
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen,gemini-3.8-flash,gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash-lite"


@dataclass(frozen=True)
class EnvVar:
    key: str
    default: str = ""


SCHEMA: tuple[EnvVar, ...] = (
    EnvVar("DISCORD_TOKEN"),
    EnvVar("ADMIN_IDS"),
    EnvVar("DEV_GUILD_ID"),
    EnvVar("DATABASE_URL", "sqlite:///data/tmns.db"),
    EnvVar("DB_RESTORE_URL"),
    EnvVar("DB_RESTORE_MODE", "missing"),
    EnvVar("GITHUB_TOKEN"),
    EnvVar("REDIS_URL"),
    EnvVar("AI_PROVIDERS", "openai,gemini,deepseek,custom"),
    EnvVar("GEMINI_API_KEYS"),
    EnvVar("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
    EnvVar("GEMINI_THINKING_LEVEL"),
    EnvVar("OPENAI_API_KEYS"),
    EnvVar("OPENAI_MODEL", "gpt-4o-mini"),
    EnvVar("DEEPSEEK_API_KEYS"),
    EnvVar("DEEPSEEK_MODEL", "deepseek-chat"),
    EnvVar("CUSTOM_BASE_URL"),
    EnvVar("CUSTOM_API_KEYS"),
    EnvVar("CUSTOM_MODEL"),
    EnvVar("AI_ROLE_PROVIDER"),
    EnvVar("AI_ALLOW_MOCK"),
    EnvVar("STARTER_LINH_THACH", "1000"),
    EnvVar("MIN_TURNS_FOR_REWARD", "10"),
    EnvVar("DAILY_REWARD_CAP", "20000"),
    EnvVar("LOG_LEVEL", "INFO"),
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
    """Chỉ các dòng KEY=giá_trị – không mô tả, không tiêu đề."""
    return "".join(f"{v.key}={v.default}\n" for v in entries)


def render_full() -> str:
    return render(SCHEMA)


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
                with rep.path.open("a", encoding="utf-8", newline="\n") as f:
                    if text and not text.endswith("\n"):
                        f.write("\n")
                    f.write(render(missing))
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
