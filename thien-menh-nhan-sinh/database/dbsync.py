"""Nạp / xuất file DB SQLite: tải từ link (Google Drive, GitHub, Dropbox, link trực tiếp), nhận file người dùng đưa lên,
kiểm tra hợp lệ, sao lưu bản cũ trước khi ghi đè.

Chỉ dùng thư viện chuẩn (urllib, gzip, zipfile, sqlite3) nên chạy được cả trên host rất tối giản.
"""
from __future__ import annotations

import asyncio
import gzip
import ipaddress
import logging
import os
import re
import shutil
import socket
import sqlite3
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

MAX_BYTES = 256 * 1024 * 1024        # trần dung lượng tải về
SQLITE_MAGIC = b"SQLite format 3\x00"
REQUIRED_TABLES = ("users", "player_wallets", "lifetimes")
BACKUP_DIR = Path("backups")


class DbSyncError(Exception):
    """Lỗi có thể hiển thị thẳng cho người dùng (tiếng Việt)."""


# ───────────────────────────── chuẩn hoá link ─────────────────────────────
def normalize_url(url: str) -> str:
    """Đổi link 'xem' của Google Drive / GitHub / Dropbox thành link tải trực tiếp."""
    u = url.strip()
    p = urllib.parse.urlparse(u)
    host = (p.hostname or "").lower()
    if p.scheme != "https":
        raise DbSyncError("Chỉ chấp nhận link https://")
    if host in ("drive.google.com", "docs.google.com"):
        m = re.search(r"/d/([\w-]{10,})", p.path) or re.search(r"(?:^|&)id=([\w-]{10,})", p.query)
        if not m:
            raise DbSyncError("Không tìm thấy ID file trong link Google Drive. Dùng link dạng https://drive.google.com/file/d/<ID>/view")
        return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t"
    if host == "github.com":
        m = re.match(r"^/([^/]+)/([^/]+)/(?:blob|raw)/(.+)$", p.path)
        if m:
            return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}"
    if host.endswith("dropbox.com"):
        q = urllib.parse.parse_qs(p.query)
        q.pop("dl", None)
        q["dl"] = ["1"]
        return urllib.parse.urlunparse(p._replace(query=urllib.parse.urlencode(q, doseq=True)))
    return u


def _check_public_host(host: str) -> None:
    """Chặn link trỏ vào mạng nội bộ (SSRF)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as e:
        raise DbSyncError(f"Không phân giải được tên miền {host}: {e}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise DbSyncError("Link trỏ tới địa chỉ nội bộ – bị chặn.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlparse(newurl)
        if p.scheme != "https":
            raise DbSyncError("Link chuyển hướng sang giao thức không an toàn.")
        _check_public_host(p.hostname or "")
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and (p.hostname or "").lower() not in ("raw.githubusercontent.com", "api.github.com", "github.com"):
            new.headers.pop("Authorization", None)  # không rò token GitHub sang host khác
            new.unredirected_hdrs.pop("Authorization", None)
        return new


def _download(url: str, dest: Path, token: str | None = None) -> None:
    url = normalize_url(url)
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    _check_public_host(host)
    headers = {"User-Agent": "ThienMenhNhanSinh-dbsync/2.0"}
    if token and host in ("raw.githubusercontent.com", "api.github.com", "github.com"):
        headers["Authorization"] = f"token {token}"
    opener = urllib.request.build_opener(_SafeRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=60) as r, open(dest, "wb") as f:
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype:
                raise DbSyncError("Link trả về trang web, không phải file. Với Google Drive hãy đặt chia sẻ 'Bất kỳ ai có đường liên kết' (Anyone with the link).")
            total = 0
            while chunk := r.read(1 << 20):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise DbSyncError(f"File quá lớn (> {MAX_BYTES // 2**20} MB).")
                f.write(chunk)
    except urllib.error.HTTPError as e:
        hint = " (repo private? đặt biến GITHUB_TOKEN)" if e.code in (401, 403, 404) and "github" in host else ""
        raise DbSyncError(f"Tải thất bại: HTTP {e.code}{hint}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise DbSyncError(f"Tải thất bại: {e}") from None


# ───────────────────────────── giải nén + kiểm tra ─────────────────────────────
def _unpack(src: Path, workdir: Path) -> Path:
    """Trả về đường dẫn file .db thật (giải nén .gz / .zip nếu cần)."""
    head = src.read_bytes()[:16] if src.stat().st_size else b""
    if head.startswith(SQLITE_MAGIC):
        return src
    out = workdir / "unpacked.db"
    if head[:2] == b"\x1f\x8b":
        with gzip.open(src, "rb") as zi, open(out, "wb") as zo:
            n = 0
            while chunk := zi.read(1 << 20):
                n += len(chunk)
                if n > MAX_BYTES * 2:
                    raise DbSyncError("File giải nén quá lớn.")
                zo.write(chunk)
        if not out.read_bytes()[:16].startswith(SQLITE_MAGIC):
            raise DbSyncError("File .gz không chứa DB SQLite.")
        return out
    if head[:2] == b"PK":
        with zipfile.ZipFile(src) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".db", ".sqlite", ".sqlite3")) and not n.endswith("/")]
            if not names:
                raise DbSyncError("File zip không chứa file .db / .sqlite.")
            info = z.getinfo(names[0])
            if info.file_size > MAX_BYTES * 2:
                raise DbSyncError("File giải nén quá lớn.")
            with z.open(info) as zi, open(out, "wb") as zo:
                shutil.copyfileobj(zi, zo)
        return out
    if head.startswith(b"version https://git-lfs"):
        raise DbSyncError("Đây là con trỏ Git LFS, không phải file thật. Hãy dùng link 'raw' của file không qua LFS (hoặc đưa lên Releases).")
    raise DbSyncError("Không phải file SQLite (.db) – cũng không phải .gz/.zip chứa .db.")


def validate_sqlite(path: Path) -> dict[str, int]:
    """Kiểm tra file là DB của bot và không hỏng. Trả về số dòng vài bảng chính để báo cho người dùng."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise DbSyncError(f"Không mở được file DB: {e}") from None
    try:
        try:
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.DatabaseError as e:
            raise DbSyncError(f"File DB hỏng hoặc không đọc được: {e}") from None
        if ok != "ok":
            raise DbSyncError(f"DB không toàn vẹn: {ok}")
        missing = [t for t in REQUIRED_TABLES if t not in names]
        if missing:
            raise DbSyncError("Đây không phải DB của Thiên Mệnh Nhân Sinh (thiếu bảng: " + ", ".join(missing) + ").")
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("users", "lifetimes", "player_wallets")}
    finally:
        conn.close()


def _prepare(src: Path, workdir: Path) -> tuple[Path, dict[str, int]]:
    db = _unpack(src, workdir)
    return db, validate_sqlite(db)


# ───────────────────────────── API cấp cao ─────────────────────────────
def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _safe_install_sync(src: Path, target: Path, workdir: Path) -> dict[str, int]:
    """(Chưa chạy bot) kiểm tra rồi thay file DB đích; bản cũ chuyển vào backups/."""
    db, stats = _prepare(src, workdir)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size:
        BACKUP_DIR.mkdir(exist_ok=True)
        shutil.copy2(target, BACKUP_DIR / f"{target.stem}_truoc_khi_nap_{_stamp()}.db")
    for ext in ("-journal", "-wal", "-shm"):
        Path(str(target) + ext).unlink(missing_ok=True)
    shutil.move(str(db), str(target))
    return stats


async def restore_on_startup(db_path: str | Path, url: str | None, mode: str = "missing") -> bool:
    """Gọi TRƯỚC khi mở DB. Tải DB từ `url` nếu file chưa có (mode=missing) hoặc luôn luôn (mode=always).
    Lỗi chỉ ghi log (bot vẫn khởi động với DB mới) – trả True nếu đã nạp thành công."""
    if not url:
        return False
    target = Path(db_path)
    exists = target.exists() and target.stat().st_size > 0
    if exists and mode != "always":
        log.info("DB đã tồn tại (%s) – bỏ qua DB_RESTORE_URL.", target)
        return False
    try:
        stats = await asyncio.to_thread(_download_and_install, url, target)
    except DbSyncError as e:
        log.error("Không nạp được DB từ DB_RESTORE_URL: %s – bot sẽ khởi động với DB trống.", e)
        return False
    log.warning("Đã nạp DB từ link: %s người chơi, %s nhân sinh.", stats["users"], stats["lifetimes"])
    return True


def _download_and_install(url: str, target: Path) -> dict[str, int]:
    with tempfile.TemporaryDirectory(prefix="tmns_dl_") as td:
        work = Path(td)
        raw = work / "download.bin"
        _download(url, raw, token=os.environ.get("GITHUB_TOKEN") or None)
        return _safe_install_sync(raw, target, work)


async def download_to_temp(url: str, workdir: Path) -> tuple[Path, dict[str, int]]:
    """Tải + giải nén + kiểm tra, KHÔNG ghi đè gì. Trả về (file .db tạm, thống kê)."""
    raw = workdir / "download.bin"
    await asyncio.to_thread(_download, url, raw, os.environ.get("GITHUB_TOKEN") or None)
    return await asyncio.to_thread(_prepare, raw, workdir)


async def prepare_upload(data_file: Path, workdir: Path) -> tuple[Path, dict[str, int]]:
    """File người dùng đưa lên Discord: giải nén + kiểm tra, KHÔNG ghi đè gì."""
    return await asyncio.to_thread(_prepare, data_file, workdir)


def gzip_file(src: Path, dest: Path) -> Path:
    with open(src, "rb") as fi, gzip.open(dest, "wb", compresslevel=6) as fo:
        shutil.copyfileobj(fi, fo)
    return dest
