"""v3: tự tạo/bổ sung .env, chuẩn hoá cấu hình, tự quay về SQLite."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import envfile
from config import Settings, _load_providers


class EnvFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / ".env"

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_full_file_when_missing(self):
        rep = envfile.ensure_env_file(self.path)
        self.assertTrue(rep.created)
        got = envfile.parse_env(self.path.read_text(encoding="utf-8"))
        for key in ("DISCORD_TOKEN", "GEMINI_API_KEYS", "GEMINI_MODEL", "DATABASE_URL", "ADMIN_IDS", "LOG_LEVEL"):
            self.assertIn(key, got)
        self.assertEqual(got["GEMINI_MODEL"], envfile.DEFAULT_GEMINI_MODEL)
        self.assertEqual(got["DATABASE_URL"], "sqlite:///data/tmns.db")
        self.assertEqual(got["DISCORD_TOKEN"], "")
        self.assertEqual(got["REDIS_URL"], "")  # mặc định KHÔNG bật Redis

    def test_file_has_only_variables_no_comments_or_blank_lines(self):
        envfile.ensure_env_file(self.path)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), len(envfile.SCHEMA))
        for ln in lines:
            self.assertRegex(ln, r"^[A-Z0-9_]+=")
        # phần tự thêm vào file cũ cũng chỉ là dòng biến
        self.path.write_text("DISCORD_TOKEN=x\n", encoding="utf-8")
        envfile.ensure_env_file(self.path)
        for ln in self.path.read_text(encoding="utf-8").splitlines():
            self.assertRegex(ln, r"^[A-Z0-9_]+=")

    def test_tops_up_missing_and_keeps_user_lines(self):
        original = 'DISCORD_TOKEN="abc.def"\nGEMINI_API_KEYS=k1,k2   # của tôi\nAI_PROVIDERS=gemini'  # không có \n cuối
        self.path.write_text(original, encoding="utf-8")
        rep = envfile.ensure_env_file(self.path)
        self.assertFalse(rep.created)
        self.assertNotIn("DISCORD_TOKEN", rep.added)
        self.assertNotIn("GEMINI_API_KEYS", rep.added)
        self.assertIn("GEMINI_MODEL", rep.added)
        text = self.path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(original))  # dòng cũ nguyên vẹn
        got = envfile.parse_env(text)
        self.assertEqual(got["DISCORD_TOKEN"], "abc.def")
        self.assertEqual(got["GEMINI_API_KEYS"], "k1,k2")
        self.assertEqual(got["AI_PROVIDERS"], "gemini")  # không bị ghi đè bằng mặc định

    def test_idempotent(self):
        envfile.ensure_env_file(self.path)
        before = self.path.read_text(encoding="utf-8")
        rep = envfile.ensure_env_file(self.path)
        self.assertEqual(rep.added, [])
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_parse_variants(self):
        got = envfile.parse_env("# c\nexport A=1\nB = 'x y'\nC=\"z\"  \nD=v # note\r\nE=\n")
        self.assertEqual(got, {"A": "1", "B": "x y", "C": "z", "D": "v", "E": ""})

    def test_unwritable_does_not_raise(self):
        # tình huống lỗi I/O thật: đường dẫn nằm dưới một file thường
        blocker = Path(self.tmp.name) / "blocker"
        blocker.write_text("x")
        rep = envfile.ensure_env_file(blocker / ".env")
        self.assertIsNotNone(rep.error)
        self.assertTrue(rep.lines())

    def test_load_env_priority(self):
        self.path.write_text("FOO_T1=from_file\nFOO_T2=from_file\nFOO_T3=from_file\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"FOO_T1": "from_host", "FOO_T2": "  "}, clear=False):
            os.environ.pop("FOO_T3", None)
            envfile.load_env(self.path)
            self.assertEqual(os.environ["FOO_T1"], "from_host")  # host thắng
            self.assertEqual(os.environ["FOO_T2"], "from_file")  # host để trống → lấy .env
            self.assertEqual(os.environ["FOO_T3"], "from_file")
            for k in ("FOO_T2", "FOO_T3"):
                os.environ.pop(k, None)


class ConfigTests(unittest.TestCase):
    def _env(self, **kw):
        base = {k: "" for k in ("GEMINI_API_KEYS", "GEMINI_API_KEY", "GEMINI_MODEL", "OPENAI_API_KEYS", "DEEPSEEK_API_KEYS",
                                 "CUSTOM_API_KEYS", "AI_PROVIDERS", "DATABASE_URL", "DISCORD_TOKEN", "AI_ALLOW_MOCK")}
        base.update(kw)
        return mock.patch.dict(os.environ, base)

    def test_blank_model_uses_default(self):
        with self._env(GEMINI_API_KEYS="k1"):
            (p,) = _load_providers()
        self.assertEqual((p.name, p.model), ("gemini", envfile.DEFAULT_GEMINI_MODEL))

    def test_singular_key_and_multiple_separators(self):
        with self._env(GEMINI_API_KEY="a", GEMINI_API_KEYS="b; c\nd, a"):
            (p,) = _load_providers()
        self.assertEqual(p.api_keys, ("b", "c", "d", "a"))

    def test_models_prefix_and_quotes_stripped(self):
        with self._env(GEMINI_API_KEYS='"k1"', GEMINI_MODEL=" 'models/gemini-3.5-flash' "):
            (p,) = _load_providers()
        self.assertEqual((p.model, p.api_keys), ("gemini-3.5-flash", ("k1",)))

    def test_model_fallback_list_cleaned(self):
        with self._env(GEMINI_API_KEYS="k1", GEMINI_MODEL="models/gemini-4-hydrogen, gemini-3.6-flash ,"):
            (p,) = _load_providers()
        self.assertEqual(p.model, "gemini-4-hydrogen,gemini-3.6-flash")

    def test_settings_clean_values(self):
        with self._env(DISCORD_TOKEN='  "tok.en" ', DATABASE_URL='"sqlite:///data/x.db"'):
            st = Settings.load()
        self.assertEqual(st.discord_token, "tok.en")
        self.assertEqual(st.database_url, "sqlite:///data/x.db")
        self.assertTrue(st.allow_mock_ai)  # không có key → AI giả lập

    def test_blank_database_url_defaults_to_sqlite(self):
        with self._env():
            self.assertEqual(Settings.load().database_url, "sqlite:///data/tmns.db")


class DbFallbackTests(unittest.TestCase):
    def test_postgres_url_without_asyncpg_falls_back_to_sqlite(self):
        from database import db as dbmod

        with mock.patch.object(dbmod, "asyncpg", None):
            d = dbmod.open_database("postgresql://u:p@host:5432/x")
        self.assertTrue(getattr(d, "is_sqlite", False))
        self.assertEqual(str(d.path), "data/tmns.db")

    def test_sqlite_url_still_sqlite(self):
        from database import db as dbmod

        d = dbmod.open_database("sqlite:///data/other.db")
        self.assertEqual(str(d.path), "data/other.db")


if __name__ == "__main__":
    unittest.main()
