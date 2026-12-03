"""Kiểm thử backend SQLite: dịch SQL PostgreSQL, kiểu dữ liệu, transaction, nạp/xuất file DB. Không cần mạng hay Discord."""
import asyncio
import gzip
import sqlite3
import tempfile
import unittest
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from database import dbsync
from database.db import UNIQUE_VIOLATIONS, open_database
from database.sqlite_db import SqliteDatabase, sqlite_path_from_url, translate


class TranslateTests(unittest.TestCase):
    def test_params_and_casts(self):
        self.assertEqual(translate("SELECT * FROM t WHERE a=$1 AND ($2::text IS NULL OR b=$2)"), "SELECT * FROM t WHERE a=?1 AND (?2 IS NULL OR b=?2)")

    def test_any_array(self):
        self.assertEqual(translate("DELETE FROM t WHERE id = ANY($1::bigint[])"), "DELETE FROM t WHERE id IN (SELECT value FROM json_each(?1))")

    def test_misc(self):
        self.assertNotIn("FOR UPDATE", translate("SELECT 1 FROM t WHERE a=$1 FOR UPDATE"))
        self.assertIn("LIKE", translate("a ILIKE $1"))
        self.assertIn("max(", translate("GREATEST(1,2)"))
        self.assertIn("min(", translate("LEAST(1,2)"))
        self.assertIn("json_extract(payload,'$.k')", translate("payload->>'k'"))
        self.assertNotIn("now()", translate("SELECT now()"))
        self.assertIn("'-'||?1||' seconds'", translate("created_at < now() - make_interval(secs => $1)"))
        self.assertIn("'-1 day'", translate("created_at > now() - interval '1 day'"))

    def test_url_parsing(self):
        self.assertEqual(sqlite_path_from_url("sqlite:///data/x.db"), "data/x.db")
        self.assertEqual(sqlite_path_from_url("sqlite:////abs/x.db"), "/abs/x.db")
        self.assertEqual(sqlite_path_from_url("x.db"), "x.db")
        self.assertIsNone(sqlite_path_from_url("postgresql://u:p@h/d"))

    def test_gdrive_github_links(self):
        self.assertIn("id=ABCDEFGHIJ12345", dbsync.normalize_url("https://drive.google.com/file/d/ABCDEFGHIJ12345/view?usp=sharing"))
        self.assertIn("id=ABCDEFGHIJ12345", dbsync.normalize_url("https://drive.google.com/open?id=ABCDEFGHIJ12345"))
        self.assertEqual(dbsync.normalize_url("https://github.com/u/r/blob/main/data/x.db"), "https://raw.githubusercontent.com/u/r/main/data/x.db")
        with self.assertRaises(dbsync.DbSyncError):
            dbsync.normalize_url("http://example.com/x.db")


class SqliteBackendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        self.db = open_database(f"sqlite:///{self.path}")
        self.assertIsInstance(self.db, SqliteDatabase)
        await self.db.connect()
        await self.db.apply_schema()

    async def asyncTearDown(self):
        await self.db.close()
        self.tmp.cleanup()

    async def test_schema_idempotent_and_has_all_tables(self):
        await self.db.apply_schema()
        n = await self.db.fetchval("SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        self.assertGreaterEqual(n, 65)

    async def test_types_roundtrip(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES($1)", 1)
        await self.db.execute("INSERT INTO player_profiles(user_id, settings) VALUES($1,$2)", 1, {"a": [1, 2], "ten": "Đại Đạo"})
        r = await self.db.fetchrow("SELECT u.user_id, u.created_at, u.is_banned, p.settings FROM users u JOIN player_profiles p USING(user_id) WHERE u.user_id=$1", 1)
        self.assertEqual(r["settings"], {"a": [1, 2], "ten": "Đại Đạo"})
        self.assertIs(r["is_banned"], False)
        self.assertIsInstance(r["created_at"], datetime)
        self.assertIsNotNone(r["created_at"].tzinfo)
        self.assertAlmostEqual(r["created_at"].timestamp(), datetime.now(timezone.utc).timestamp(), delta=5)
        self.assertEqual(dict(r)["user_id"], 1)
        self.assertEqual(r[0], 1)

    async def test_uuid_default_and_type(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(5)")
        a = await self.db.fetchrow("INSERT INTO player_skills(user_id, asset_key, name, world_key, family) VALUES(5,'k','n','w','f') RETURNING asset_uid")
        b = await self.db.fetchrow("SELECT asset_uid FROM player_skills WHERE user_id=5")
        self.assertEqual(str(uuid.UUID(str(b["asset_uid"]))), str(b["asset_uid"]))
        self.assertIsInstance(b["asset_uid"], uuid.UUID)
        self.assertIsNotNone(a)

    async def test_unicode_ilike(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(6)")
        await self.db.execute("INSERT INTO player_titles(user_id,title_key,name) VALUES(6,'a','Đại Đế Vô Song')")
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM player_titles WHERE name ILIKE $1", "%đại đế%"), 1)
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM player_titles WHERE name ILIKE $1", "%ĐẠI%"), 1)
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM player_titles WHERE name ILIKE $1", "%dai%"), 0)

    async def test_any_array_delete(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(7)")
        for i in range(4):
            await self.db.execute("INSERT INTO player_titles(user_id,title_key,name) VALUES(7,$1,'x')", f"k{i}")
        await self.db.execute("DELETE FROM player_titles WHERE title_key = ANY($1::text[])", ["k0", "k2"])
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM player_titles WHERE user_id=7"), 2)

    async def test_status_string_and_returning(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(8)")
        self.assertTrue((await self.db.execute("DELETE FROM users WHERE user_id=8")).endswith("1"))
        self.assertFalse((await self.db.execute("DELETE FROM users WHERE user_id=8")).endswith("1"))
        self.assertEqual(await self.db.fetchval("INSERT INTO users(user_id) VALUES(9) ON CONFLICT DO NOTHING RETURNING user_id"), 9)
        self.assertIsNone(await self.db.fetchval("INSERT INTO users(user_id) VALUES(9) ON CONFLICT DO NOTHING RETURNING user_id"))

    async def test_transaction_commit_rollback_and_implicit_conn(self):
        async with self.db.transaction() as conn:
            await conn.execute("INSERT INTO users(user_id) VALUES(10)")
            await self.db.execute("INSERT INTO users(user_id) VALUES(11)")  # quên conn= vẫn cùng transaction, không treo
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM users"), 2)
        with self.assertRaises(RuntimeError):
            async with self.db.transaction() as conn:
                await conn.execute("INSERT INTO users(user_id) VALUES(12)")
                raise RuntimeError("boom")
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM users WHERE user_id=12"), 0)

    async def test_nested_savepoint(self):
        async with self.db.transaction() as conn:
            await conn.execute("INSERT INTO users(user_id) VALUES(20)")
            with self.assertRaises(ValueError):
                async with self.db.transaction() as inner:
                    await inner.execute("INSERT INTO users(user_id) VALUES(21)")
                    raise ValueError
        self.assertEqual(sorted(r[0] for r in await self.db.fetch("SELECT user_id FROM users")), [20])

    async def test_transactions_are_serialised(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(30)")
        await self.db.execute("INSERT INTO player_wallets(user_id, balance) VALUES(30, 0)")

        async def bump():
            async with self.db.transaction() as conn:
                v = await conn.fetchval("SELECT balance FROM player_wallets WHERE user_id=30 FOR UPDATE")
                await asyncio.sleep(0)
                await conn.execute("UPDATE player_wallets SET balance=$1 WHERE user_id=30", v + 1)
        await asyncio.gather(*[bump() for _ in range(25)])
        self.assertEqual(await self.db.fetchval("SELECT balance FROM player_wallets WHERE user_id=30"), 25)

    async def test_unique_violation_mapped(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(40)")
        with self.assertRaises(UNIQUE_VIOLATIONS):
            await self.db.execute("INSERT INTO users(user_id) VALUES(40)")
        # CHECK không bị nhầm thành UNIQUE
        with self.assertRaises(sqlite3.IntegrityError) as cm:
            await self.db.execute("INSERT INTO player_wallets(user_id, balance) VALUES(40, -1)")
        self.assertNotIsInstance(cm.exception, UNIQUE_VIOLATIONS)

    async def test_foreign_key_cascade(self):
        await self.db.execute("INSERT INTO users(user_id) VALUES(50)")
        await self.db.execute("INSERT INTO player_wallets(user_id) VALUES(50)")
        await self.db.execute("DELETE FROM users WHERE user_id=50")
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM player_wallets WHERE user_id=50"), 0)

    async def test_executemany(self):
        await self.db.executemany("INSERT INTO users(user_id) VALUES($1)", [(60,), (61,), (62,)])
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM users"), 3)


class DbSyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db = SqliteDatabase(self.dir / "live.db")
        await self.db.connect()
        await self.db.apply_schema()
        await self.db.execute("INSERT INTO users(user_id) VALUES(1)")

    async def asyncTearDown(self):
        await self.db.close()
        self.tmp.cleanup()

    async def test_snapshot_validate_and_pack_formats(self):
        snap = await self.db.snapshot(self.dir / "snap.db")
        self.assertEqual(dbsync.validate_sqlite(snap)["users"], 1)
        gz = dbsync.gzip_file(snap, self.dir / "snap.db.gz")
        with zipfile.ZipFile(self.dir / "snap.zip", "w") as z:
            z.write(snap, "thu_muc/tmns.db")
        for f in (snap, gz, self.dir / "snap.zip"):
            work = self.dir / f"w_{f.name}"
            work.mkdir()
            db, stats = await dbsync.prepare_upload(f, work)
            self.assertEqual(stats["users"], 1, f.name)

    async def test_rejects_garbage_and_foreign_sqlite(self):
        bad = self.dir / "bad.db"
        bad.write_bytes(b"<html>login</html>")
        with self.assertRaises(dbsync.DbSyncError):
            await dbsync.prepare_upload(bad, self.dir)
        other = self.dir / "other.db"
        c = sqlite3.connect(other); c.execute("CREATE TABLE x(a)"); c.commit(); c.close()
        with self.assertRaises(dbsync.DbSyncError) as cm:
            await dbsync.prepare_upload(other, self.dir)
        self.assertIn("thiếu bảng", str(cm.exception))

    async def test_replace_with_keeps_backup_and_new_data(self):
        other = SqliteDatabase(self.dir / "other.db")
        await other.connect(); await other.apply_schema()
        await other.executemany("INSERT INTO users(user_id) VALUES($1)", [(100,), (101,)])
        snap = await other.snapshot(self.dir / "other_snap.db")
        await other.close()
        backup = self.dir / "bk" / "old.db"
        await self.db.replace_with(snap, keep_backup=backup)
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM users"), 2)
        self.assertEqual(dbsync.validate_sqlite(backup)["users"], 1)  # bản cũ còn nguyên
        await self.db.execute("INSERT INTO users(user_id) VALUES(102)")  # vẫn ghi được sau khi thay
        self.assertEqual(await self.db.fetchval("SELECT count(*) FROM users"), 3)

    async def test_restore_on_startup_only_when_missing(self):
        calls = []
        orig = dbsync._download_and_install
        dbsync._download_and_install = lambda url, target: calls.append(url) or {"users": 0, "lifetimes": 0}
        try:
            self.assertFalse(await dbsync.restore_on_startup(self.dir / "live.db", "https://x/y.db", "missing"))
            self.assertEqual(calls, [])
            self.assertTrue(await dbsync.restore_on_startup(self.dir / "new.db", "https://x/y.db", "missing"))
            self.assertTrue(await dbsync.restore_on_startup(self.dir / "live.db", "https://x/y.db", "always"))
            self.assertFalse(await dbsync.restore_on_startup(self.dir / "new2.db", None))
        finally:
            dbsync._download_and_install = orig


if __name__ == "__main__":
    unittest.main()


class _FakeResp:
    def __init__(self, data: bytes, ctype: str = "application/octet-stream"):
        import io
        self._b, self.headers = io.BytesIO(data), {"Content-Type": ctype}

    def read(self, n=-1):
        return self._b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class DownloadTests(unittest.IsolatedAsyncioTestCase):
    """Tải file bằng urllib giả (không dùng mạng thật)."""

    def setUp(self):
        import urllib.request
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self._orig = (urllib.request.build_opener, dbsync._check_public_host)
        dbsync._check_public_host = lambda host: None
        self.urllib = urllib.request

    def tearDown(self):
        self.urllib.build_opener, dbsync._check_public_host = self._orig
        self.tmp.cleanup()

    def _serve(self, resp):
        class Op:
            def open(self, req, timeout=0):
                return resp
        self.urllib.build_opener = lambda *a, **k: Op()

    async def test_download_ok_and_html_rejected(self):
        db = SqliteDatabase(self.dir / "src.db")
        await db.connect(); await db.apply_schema(); await db.execute("INSERT INTO users(user_id) VALUES(1)")
        snap = await db.snapshot(self.dir / "snap.db"); await db.close()
        self._serve(_FakeResp(gzip.compress(snap.read_bytes())))
        target = self.dir / "out" / "tmns.db"
        stats = await __import__("asyncio").to_thread(dbsync._download_and_install, "https://drive.google.com/file/d/ABCDEFGHIJ12345/view", target)
        self.assertEqual(stats["users"], 1)
        self.assertTrue(target.exists())
        self._serve(_FakeResp(b"<html>Sign in</html>", "text/html; charset=utf-8"))
        with self.assertRaises(dbsync.DbSyncError) as cm:
            await __import__("asyncio").to_thread(dbsync._download, "https://drive.google.com/file/d/ABCDEFGHIJ12345/view", self.dir / "x.bin")
        self.assertIn("chia sẻ", str(cm.exception))

    async def test_size_cap(self):
        orig = dbsync.MAX_BYTES
        dbsync.MAX_BYTES = 1000
        try:
            self._serve(_FakeResp(b"x" * 5000))
            with self.assertRaises(dbsync.DbSyncError):
                await __import__("asyncio").to_thread(dbsync._download, "https://example.com/a.db", self.dir / "x.bin")
        finally:
            dbsync.MAX_BYTES = orig

    def test_private_hosts_blocked(self):
        dbsync._check_public_host = self._orig[1]
        for host in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "localhost"):
            with self.assertRaises(dbsync.DbSyncError, msg=host):
                dbsync._check_public_host(host)
