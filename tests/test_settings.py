import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import settings


class SettingsTest(unittest.TestCase):
    def test_save_load_and_independent_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "config"
            with patch.object(settings, "SETTINGS_FILE", folder / "settings.json"), \
                 patch.object(settings, "STATS_FILE", folder / "stats.json"):
                settings.save_settings({"language": "ru", "resolution": [800, 600]})
                settings.save_stats({"wins": 3})
                self.assertEqual(settings.load_settings()["language"], "ru")
                self.assertEqual(settings.load_stats(), {"wins": 3})
                self.assertTrue(folder.is_dir())

    def test_migration_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "old"
            legacy.mkdir()
            (legacy / "stats.json").write_text('{"wins": 4}', encoding="utf-8")
            dest = root / "new" / "stats.json"
            with patch.object(settings.sys, "frozen", True, create=True), \
                 patch.object(settings.sys, "executable", str(legacy / "app")):
                settings._migrate_legacy_file(dest)
                self.assertEqual(json.loads(dest.read_text()), {"wins": 4})
                dest.write_text('{"wins": 5}')
                settings._migrate_legacy_file(dest)
                self.assertEqual(json.loads(dest.read_text()), {"wins": 5})

    def test_smoke_from_another_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                       XDG_CONFIG_HOME=tmp, APPDATA=tmp)
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve().parents[1] / "main.py"),
                 "--smoke-test"], cwd=tmp, env=env, capture_output=True,
                text=True, timeout=180)
            self.assertEqual(result.returncode, 0,
                             f"smoke failed:\n{result.stdout}\n{result.stderr}")


if __name__ == "__main__":
    unittest.main()
