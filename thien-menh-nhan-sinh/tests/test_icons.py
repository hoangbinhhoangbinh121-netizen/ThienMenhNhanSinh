import json
import unittest
from pathlib import Path

from ui.icons import ASSETS, FALLBACK, TABLE_ICON
from worlds.shared.world_registry import WorldRegistry


class IconTests(unittest.TestCase):
    def test_every_icon_has_png_and_manifest(self):
        man = {m["key"]: m for m in json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))}
        self.assertEqual(set(man), set(FALLBACK))
        for m in man.values():
            png = (ASSETS / m["file"]).read_bytes()
            self.assertTrue(png.startswith(b"\x89PNG"))
            self.assertLess(len(png), 256_000)  # giới hạn emoji Discord
            self.assertRegex(m["name"], r"^[A-Za-z0-9_]{2,32}$")

    def test_every_world_and_table_has_icon(self):
        for k in WorldRegistry().discover().keys():
            self.assertIn(f"w_{k}", FALLBACK)
        for v in TABLE_ICON.values():
            self.assertIn(v, FALLBACK)


if __name__ == "__main__":
    unittest.main()
