"""Backend SQLite (một file .db duy nhất) – thay thế PostgreSQL khi không có máy chủ DB.

Giữ NGUYÊN giao diện của `database.db.Database` (fetch / fetchrow / fetchval / execute / executemany / transaction),
nên toàn bộ phần còn lại của bot không phải sửa. Câu SQL viết theo cú pháp PostgreSQL ($1, ::text, now(), ILIKE,
FOR UPDATE, ANY($1::bigint[]), ->>, GREATEST/LEAST, make_interval…) được dịch tự động sang SQLite và cache lại.
Schema cũng được dịch từ chính `schema.sql` (một nguồn duy nhất, không có hai bản schema để lệch nhau).

Thiết kế:
* MỘT kết nối, chạy trong MỘT luồng riêng ⇒ không chặn event loop, không đụng nhau giữa các luồng.
* `transaction()` giữ khoá toàn cục ⇒ giao dịch tuần tự (thay cho `SELECT … FOR UPDATE`).
* Bên trong transaction, các lệnh gọi quên truyền `conn=` vẫn dùng cùng transaction (tránh tự khoá chết).
* Một file duy nhất (journal_mode=DELETE, không có file -wal/-shm) ⇒ dễ sao lưu, tải lên/xuống, đưa lên GitHub.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import re
import shutil
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, AsyncIterator

log = logging.getLogger(__name__)

SCHEMA = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 1
LOCK_TIMEOUT = 90.0  # giây; quá hạn ⇒ báo lỗi rõ ràng thay vì treo vĩnh viễn

NOW_SQL = "strftime('%Y-%m-%d %H:%M:%f','now')"
UUID_SQL = ("lower(hex(randomblob(4))||'-'||hex(randomblob(2))||'-4'||substr(hex(randomblob(2)),2)||'-'||"
            "substr('89ab',abs(random())%4+1,1)||substr(hex(randomblob(2)),2)||'-'||hex(randomblob(6)))")


class UniqueViolationError(sqlite3.IntegrityError):
    """Tương đương asyncpg.UniqueViolationError."""


# ───────────────────────────── kiểu dữ liệu ─────────────────────────────
def _fmt_dt(dt: datetime) -> str:
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S.") + f"{dt.microsecond // 1000:03d}"


def _json_default(o: Any):
    if isinstance(o, datetime):
        return _fmt_dt(o)
    if isinstance(o, (uuid.UUID, Decimal)):
        return str(o)
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    raise TypeError(f"không mã hoá được {type(o).__name__}")


def _param(v: Any) -> Any:
    if v is None or isinstance(v, (str, int, float, bytes)):
        return v
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v, ensure_ascii=False, default=_json_default)
    if isinstance(v, datetime):
        return _fmt_dt(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, Decimal):
        return float(v)
    return v


def _conv_ts(b: bytes) -> datetime:
    s = b.decode()
    dt = datetime.fromisoformat(s.replace(" ", "T"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _conv_json(b: bytes) -> Any:
    s = b.decode()
    try:
        return json.loads(s)
    except ValueError:
        return s  # chuỗi thô (ghi không qua json.dumps)


sqlite3.register_converter("TIMESTAMPTZ", _conv_ts)
sqlite3.register_converter("JSONB", _conv_json)
sqlite3.register_converter("UUID", lambda b: uuid.UUID(b.decode()))
sqlite3.register_converter("BOOLEAN", lambda b: bool(int(b)))


@lru_cache(maxsize=256)
def _like_regex(pattern: str, escape: str | None) -> re.Pattern:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if escape and c == escape and i + 1 < len(pattern):
            i += 1
            out.append(re.escape(pattern[i]))
        elif c == "%":
            out.append(".*")
        elif c == "_":
            out.append(".")
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("".join(out), re.S | re.I)


def _like(pattern, value, escape=None):
    """LIKE không phân biệt hoa/thường theo Unicode (ILIKE của PostgreSQL; LIKE gốc của SQLite chỉ ASCII)."""
    if pattern is None or value is None:
        return None
    return 1 if _like_regex(str(pattern).casefold(), escape).fullmatch(str(value).casefold()) else 0


# ───────────────────────────── dịch SQL PostgreSQL → SQLite ─────────────────────────────
_RE_ANY = re.compile(r"=\s*ANY\(\s*\$(\d+)\s*(?:::\s*\w+(?:\[\])?)?\s*\)", re.I)
_RE_CAST = re.compile(r"::\s*[A-Za-z_]+(?:\[\])?")
_RE_PARAM = re.compile(r"\$(\d+)")
_RE_FORUPD = re.compile(r"\s+FOR\s+(?:UPDATE|SHARE)(?:\s+SKIP\s+LOCKED|\s+NOWAIT)?", re.I)
_RE_AGO_FN = re.compile(r"now\(\)\s*-\s*make_interval\(\s*(\w+)\s*=>\s*(\?\d+)\s*\)", re.I)
_RE_AGO_LIT = re.compile(r"now\(\)\s*-\s*interval\s*'(\d+)\s+(\w+?)s?'", re.I)
_RE_NOW = re.compile(r"\bnow\(\)", re.I)
_RE_JSONTXT = re.compile(r"([A-Za-z_][\w.]*)\s*->>\s*'(\w+)'")
_UNITS = {"secs": "seconds", "sec": "seconds", "seconds": "seconds", "mins": "minutes", "minutes": "minutes",
          "hours": "hours", "days": "days", "weeks": "days", "months": "months", "years": "years"}


@lru_cache(maxsize=2048)
def translate(sql: str) -> str:
    s = _RE_ANY.sub(lambda m: f"IN (SELECT value FROM json_each(${m.group(1)}))", sql)
    s = _RE_CAST.sub("", s)
    s = _RE_PARAM.sub(r"?\1", s)
    s = re.sub(r"\bILIKE\b", "LIKE", s, flags=re.I)
    s = _RE_FORUPD.sub("", s)
    s = _RE_AGO_FN.sub(lambda m: f"strftime('%Y-%m-%d %H:%M:%f','now','-'||{m.group(2)}||' {_UNITS.get(m.group(1).lower(), m.group(1))}')", s)
    s = _RE_AGO_LIT.sub(lambda m: f"strftime('%Y-%m-%d %H:%M:%f','now','-{m.group(1)} {_UNITS.get(m.group(2).lower(), m.group(2))}')", s)
    s = _RE_NOW.sub(NOW_SQL, s)
    s = re.sub(r"\bGREATEST\(", "max(", s, flags=re.I)
    s = re.sub(r"\bLEAST\(", "min(", s, flags=re.I)
    s = _RE_JSONTXT.sub(r"json_extract(\1,'$.\2')", s)
    return s


def translate_schema(pg: str) -> str:
    """Dịch schema.sql (PostgreSQL) thành DDL SQLite."""
    # Khối DO $$ … FOREACH tạo 5 bảng cùng cấu trúc → mở ra thành lệnh CREATE thường.
    def expand(m: re.Match) -> str:
        block = m.group(0)
        tables = re.findall(r"'(\w+)'", re.search(r"ARRAY\[(.*?)\]\s+LOOP", block, re.S).group(1))
        tpl = re.search(r"\$f\$(.*?)\$f\$", block, re.S).group(1)
        idx = re.search(r"format\('(CREATE INDEX[^']*)',\s*t\s*\|\|\s*'(\w+)',\s*t\)", block)
        assert tables and "%I" in tpl and idx, "Không đọc được khối DO $$ trong schema.sql"
        out = []
        for t in tables:
            out.append(tpl.replace("%I", t).strip() + ";")
            out.append(f"CREATE INDEX IF NOT EXISTS {t}{idx.group(2)} ON {t} (user_id, status);")
        return "\n".join(out)

    s = re.sub(r"DO\s+\$\$.*?END\s+\$\$;", expand, pg, flags=re.S)
    s = re.sub(r"\bBIGSERIAL\s+PRIMARY\s+KEY\b", "INTEGER PRIMARY KEY AUTOINCREMENT", s, flags=re.I)
    s = re.sub(r"DEFAULT\s+now\(\)", f"DEFAULT ({NOW_SQL})", s, flags=re.I)
    s = re.sub(r"DEFAULT\s+gen_random_uuid\(\)", f"DEFAULT ({UUID_SQL})", s, flags=re.I)
    # "JSONB TEXT": tên kiểu đầu tiên chọn bộ chuyển đổi Python, chữ TEXT ép affinity TEXT (không bị đổi sang số).
    for t in ("JSONB", "TIMESTAMPTZ", "UUID"):
        s = re.sub(rf"\b{t}\b", f"{t} TEXT", s)
    s = _RE_CAST.sub("", s)
    return s


# ───────────────────────────── Record (giống asyncpg.Record) ─────────────────────────────
class Record:
    __slots__ = ("_values", "_index", "_keys")

    def __init__(self, keys: tuple[str, ...], index: dict[str, int], values: tuple):
        self._keys, self._index, self._values = keys, index, values

    def __getitem__(self, k):
        if isinstance(k, str):
            return self._values[self._index[k]]
        return self._values[k]

    def get(self, k, default=None):
        i = self._index.get(k)
        return default if i is None else self._values[i]

    def keys(self):
        return iter(self._keys)

    def values(self):
        return iter(self._values)

    def items(self):
        return iter(zip(self._keys, self._values))

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __contains__(self, k):
        return k in self._index

    def __eq__(self, o):
        return isinstance(o, Record) and o._values == self._values and o._keys == self._keys

    def __hash__(self):
        try:
            return hash((self._keys, self._values))
        except TypeError:  # có giá trị dict/list (JSON)
            return id(self)

    def __repr__(self):
        return "<Record " + " ".join(f"{k}={v!r}" for k, v in zip(self._keys, self._values)) + ">"


# ───────────────────────────── kết nối + luồng thực thi ─────────────────────────────
def _open(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES, isolation_level=None, check_same_thread=False, timeout=15)
    conn.create_function("like", 2, _like, deterministic=True)
    conn.create_function("like", 3, _like, deterministic=True)
    conn.create_function("lower", 1, lambda x: x.lower() if isinstance(x, str) else x, deterministic=True)
    conn.create_function("upper", 1, lambda x: x.upper() if isinstance(x, str) else x, deterministic=True)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def _status(sql: str, n: int) -> str:
    """Giống chuỗi trạng thái của asyncpg: 'UPDATE 3', 'DELETE 1', 'INSERT 0 1'."""
    verb = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ""
    return f"INSERT 0 {n}" if verb == "INSERT" else f"{verb} {n}" if verb in ("UPDATE", "DELETE") else "OK"


def _run_query(conn: sqlite3.Connection, sql: str, args: tuple, mode: str):
    """mode: rows | one | val | exec. Chạy trong luồng DB."""
    try:
        cur = conn.execute(sql, tuple(_param(a) for a in args))
        if cur.description is None:
            return _status(sql, max(cur.rowcount, 0)) if mode == "exec" else None
        keys = tuple(d[0] for d in cur.description)
        index = {k: i for i, k in enumerate(keys)}
        if mode == "one":
            r = cur.fetchone()
            cur.fetchall()
            return Record(keys, index, tuple(r)) if r is not None else None
        rows = cur.fetchall()
        if mode == "val":
            return rows[0][0] if rows else None
        if mode == "exec":
            return _status(sql, len(rows))
        return [Record(keys, index, tuple(r)) for r in rows]
    except sqlite3.IntegrityError as e:
        if "UNIQUE constraint failed" in str(e):
            raise UniqueViolationError(str(e)) from None
        raise


def _run_many(conn: sqlite3.Connection, sql: str, rows: list[tuple], own_tx: bool) -> None:
    data = [tuple(_param(a) for a in r) for r in rows]
    if own_tx:
        conn.execute("BEGIN IMMEDIATE")
    try:
        conn.executemany(sql, data)
        if own_tx:
            conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        if own_tx:
            conn.execute("ROLLBACK")
        if "UNIQUE constraint failed" in str(e):
            raise UniqueViolationError(str(e)) from None
        raise
    except BaseException:
        if own_tx and conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


class _Tx:
    """Đối tượng `conn` trong `async with db.transaction() as conn` (tương đương asyncpg.Connection)."""

    def __init__(self, db: "SqliteDatabase"):
        self._db, self.closed, self._sp = db, False, 0

    def _check(self):
        if self.closed:
            raise RuntimeError("Transaction đã đóng")

    async def fetch(self, sql, *args):
        self._check()
        return await self._db._call(_run_query, translate(sql), args, "rows")

    async def fetchrow(self, sql, *args):
        self._check()
        return await self._db._call(_run_query, translate(sql), args, "one")

    async def fetchval(self, sql, *args):
        self._check()
        return await self._db._call(_run_query, translate(sql), args, "val")

    async def execute(self, sql, *args):
        self._check()
        return await self._db._call(_run_query, translate(sql), args, "exec")

    async def executemany(self, sql, rows):
        self._check()
        if rows:
            await self._db._call(_run_many, translate(sql), list(rows), False)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator["_Tx"]:
        """Transaction lồng nhau = SAVEPOINT."""
        self._sp += 1
        name = f"sp{self._sp}"
        await self.execute(f"SAVEPOINT {name}")
        try:
            yield self
        except BaseException:
            await self.execute(f"ROLLBACK TO {name}")
            await self.execute(f"RELEASE {name}")
            raise
        else:
            await self.execute(f"RELEASE {name}")


_current_tx: contextvars.ContextVar[_Tx | None] = contextvars.ContextVar("tmns_sqlite_tx", default=None)


class SqliteDatabase:
    is_sqlite = True

    def __init__(self, path: str | Path, min_size: int = 0, max_size: int = 0) -> None:
        self.path = Path(str(path))
        self._conn: sqlite3.Connection | None = None
        self._exec = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tmns-sqlite")
        self._lock: asyncio.Lock | None = None
        self.dsn = f"sqlite:///{self.path}"

    # ---- vòng đời
    async def _call(self, fn, *a):
        return await asyncio.get_running_loop().run_in_executor(self._exec, fn, self._conn, *a)

    async def connect(self) -> None:
        self._lock = asyncio.Lock()
        target = ":memory:" if str(self.path) == ":memory:" else str(self.path)
        if target != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await asyncio.get_running_loop().run_in_executor(self._exec, _open, target)
        log.info("SQLite: %s (v%s)", target, sqlite3.sqlite_version)

    async def close(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            await asyncio.get_running_loop().run_in_executor(self._exec, conn.close)
        self._exec.shutdown(wait=False)

    async def apply_schema(self) -> None:
        """Chạy lại toàn bộ `CREATE … IF NOT EXISTS` mỗi lần khởi động ⇒ DB cũ nhập từ nơi khác tự được bổ sung bảng mới."""
        ddl = _schema_ddl()

        def work(conn: sqlite3.Connection):
            try:
                conn.executescript("BEGIN;\n" + ddl + "\nCOMMIT;")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES(?)", (SCHEMA_VERSION,))

        async with self._lock:
            await self._call(work)

    # ---- truy vấn
    async def _acquire(self):
        try:
            await asyncio.wait_for(self._lock.acquire(), LOCK_TIMEOUT)
        except asyncio.TimeoutError:
            raise RuntimeError("SQLite: chờ khoá quá lâu (một transaction khác đang treo?)") from None

    async def _any(self, conn, kind: str, sql: str, args: tuple, mode: str | None = None):
        tx = conn if isinstance(conn, _Tx) else _current_tx.get()
        if tx is not None and not tx.closed:
            return await getattr(tx, kind)(sql, *args)
        await self._acquire()
        try:
            return await getattr(_Tx(self), kind)(sql, *args)
        finally:
            self._lock.release()

    async def fetch(self, sql: str, *args: Any, conn=None) -> list[Record]:
        return await self._any(conn, "fetch", sql, args)

    async def fetchrow(self, sql: str, *args: Any, conn=None) -> Record | None:
        return await self._any(conn, "fetchrow", sql, args)

    async def fetchval(self, sql: str, *args: Any, conn=None) -> Any:
        return await self._any(conn, "fetchval", sql, args)

    async def execute(self, sql: str, *args: Any, conn=None) -> str:
        return await self._any(conn, "execute", sql, args)

    async def executemany(self, sql: str, rows: list[tuple], conn=None) -> None:
        if not rows:
            return
        tx = conn if isinstance(conn, _Tx) else _current_tx.get()
        if tx is not None and not tx.closed:
            return await tx.executemany(sql, rows)
        await self._acquire()
        try:
            await self._call(_run_many, translate(sql), list(rows), True)
        finally:
            self._lock.release()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[_Tx]:
        outer = _current_tx.get()
        if outer is not None and not outer.closed:  # lồng nhau
            async with outer.transaction() as t:
                yield t
            return
        await self._acquire()
        tx = _Tx(self)
        token = None
        try:
            await self._call(lambda c: c.execute("BEGIN IMMEDIATE"))
            token = _current_tx.set(tx)
            try:
                yield tx
            except BaseException:
                tx.closed = True
                await asyncio.shield(self._call(lambda c: c.in_transaction and c.execute("ROLLBACK")))
                raise
            else:
                await self._call(lambda c: c.execute("COMMIT"))
        finally:
            tx.closed = True
            if token is not None:
                _current_tx.reset(token)
            self._lock.release()

    # ---- tiện ích file (sao lưu / thay DB)
    async def snapshot(self, dest: str | Path) -> Path:
        """Sao chép nhất quán toàn bộ DB ra file `dest` (API backup của SQLite, an toàn khi bot đang chạy)."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.unlink()

        def work(conn: sqlite3.Connection):
            out = sqlite3.connect(str(dest))
            try:
                conn.backup(out)
            finally:
                out.close()

        await self._acquire()
        try:
            await self._call(work)
        finally:
            self._lock.release()
        return dest

    async def replace_with(self, new_file: str | Path, keep_backup: Path | None = None) -> None:
        """Thay toàn bộ DB đang chạy bằng `new_file` (đã kiểm tra hợp lệ). Giữ bản cũ ở `keep_backup` nếu có."""
        new_file = Path(new_file)
        await self._acquire()
        try:
            if keep_backup is not None and self.path.exists():
                def work(conn: sqlite3.Connection):
                    out = sqlite3.connect(str(keep_backup))
                    try:
                        conn.backup(out)
                    finally:
                        out.close()
                keep_backup.parent.mkdir(parents=True, exist_ok=True)
                await self._call(work)
            await asyncio.get_running_loop().run_in_executor(self._exec, self._conn.close)
            self._conn = None
            shutil.move(str(new_file), str(self.path))
            for ext in ("-journal", "-wal", "-shm"):
                Path(str(self.path) + ext).unlink(missing_ok=True)
            self._conn = await asyncio.get_running_loop().run_in_executor(self._exec, _open, str(self.path))
        finally:
            self._lock.release()
        await self.apply_schema()


@lru_cache(maxsize=1)
def _schema_ddl() -> str:
    head = f"CREATE TABLE IF NOT EXISTS schema_migrations (version INT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT ({NOW_SQL}));\n"
    return translate_schema(head + SCHEMA.read_text(encoding="utf-8"))


def sqlite_path_from_url(url: str) -> str | None:
    """'sqlite:///data/tmns.db' → 'data/tmns.db'; 'sqlite:////abs/x.db' → '/abs/x.db'; 'x.db' → 'x.db'. Không phải SQLite → None."""
    u = (url or "").strip()
    if u.lower().startswith("sqlite"):
        rest = u.split(":", 1)[1] if ":" in u else ""
        if rest.startswith("///"):
            rest = rest[3:]
        elif rest.startswith("//"):
            rest = rest[2:]
        return rest.split("?", 1)[0] or "data/tmns.db"
    if u.lower().endswith((".db", ".sqlite", ".sqlite3")) and "://" not in u:
        return u
    return None
