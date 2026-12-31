import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "ui_manager"
sys.path.insert(0, str(APP))
import operations as ops
import preferences
import web


class MigrationTests(unittest.TestCase):
    def test_start_and_restart_ignore_legacy_actions_and_keep_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            config = root / "config"
            contents = {
                "custom_components/sonoff/manifest.json": '{"domain":"sonoff","version":"3.13.3"}',
                "www/ui-components/mushroom/mushroom.js": "existing card",
                "ui-manager/backups/sonoff/20261217-120000/manifest.json": '{"domain":"sonoff","version":"3.13.3"}',
                "ui-manager/reports/latest.txt": "stable report",
                "ui-manager/alpha-reports/old.txt": "lab report",
                "ui-manager/alpha-card-backups/mushroom/old/mushroom.js": "lab backup",
            }
            for name, data in contents.items():
                path = config / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data, encoding="utf-8")
            options = root / "options.json"
            options.write_text(json.dumps({
                "diagnostic_only_enabled": True, "local_inventory_enabled": True,
                "restore_backup_enabled": True, "restore_component": "sonofflan",
                "restore_backup": "latest", **{item["option"]: True for item in ops.catalog()},
            }), encoding="utf-8")
            original_options = options.read_bytes()
            with patch.object(ops, "ROOT", config), patch.object(ops, "OPTIONS", options), \
                    patch("http.server.HTTPServer") as http_server, patch.object(ops, "execute") as execute, \
                    patch.object(ops, "run_script") as run_script, \
                    patch.object(preferences, "migrate", return_value=("completada", "Preferencias conservadas")):
                before = {name: ops.snapshot(config / name) for name in contents}
                first = runpy.run_path(str(APP / "web.py"), run_name="__main__")
                first["PENDING"]["previous"] = (9999999, {})
                second = runpy.run_path(str(APP / "web.py"), run_name="__main__")
                self.assertFalse(second["PENDING"])
                self.assertNotEqual(first["CSRF"], second["CSRF"])
                self.assertEqual(http_server.return_value.serve_forever.call_count, 2)
                execute.assert_not_called()
                run_script.assert_not_called()
                self.assertEqual(before, {name: ops.snapshot(config / name) for name in contents})
                self.assertEqual(original_options, options.read_bytes())
                self.assertEqual(set(p.relative_to(config).as_posix() for p in config.rglob("*") if p.is_file()), set(contents))

    def test_official_identity_and_inert_entrypoint(self):
        config = (APP / "config.yaml").read_text(encoding="utf-8")
        for text in ('slug: ui_manager', 'version: "1.4.1"', 'stage: stable',
                     'image: ghcr.io/abel-smart-home/smart-home-ui-manager',
                     'boot: manual_only', 'ingress: true', 'path: /config', 'schema:',
                     '  minimum_free_space_mb: int(50,5000)', '  max_integration_backups: int(1,20)'):
            self.assertIn(text, config.splitlines() if not text.startswith('path:') else [line.strip() for line in config.splitlines()])
        script = (APP / "run.sh").read_text(encoding="utf-8")
        self.assertIn("exec python3 /web.py", script)
        self.assertNotIn("bashio::config", script)
        with patch.dict(os.environ, {"UI_MANAGER_APP_VERSION": "1.4.1"}):
            self.assertIn("<p>1.4.1</p>", web.page(""))


if __name__ == "__main__":
    unittest.main()
