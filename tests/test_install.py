import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui_manager"))
import component_manager as manager
import operations as ops
import register_resource as resources


class InstallTests(unittest.TestCase):
    def test_catalog_and_frontend_hash_gate(self):
        _, entries = manager.load_catalog(Path(__file__).resolve().parents[1] / "ui_manager/components.json")
        self.assertEqual(len(entries), 6)
        items = ops.catalog()
        approved = next(entry for entry in items if entry["id"] == "mushroom")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / "www/ui-components/mushroom/mushroom.js"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"previous")
            current = []

            def fake_download(url, destination):
                self.assertEqual(url, approved["url"])
                destination.write_bytes(b"fixture")
                return True

            def change(base, expected, desired):
                self.assertEqual(current, expected)
                current[:] = [{**row, "id": "test-id"} for row in desired]
                return list(current)

            with (
                patch.object(ops, "ROOT", root),
                patch.object(manager, "download", side_effect=fake_download),
                patch.object(ops, "run_script", return_value=(0, "ok")),
                patch.object(ops.preferences, "effective", return_value=ops.preferences.DEFAULTS),
                patch.object(ops, "resource_review", side_effect=lambda *_: {"recursos encontrados": list(current)}),
                patch.object(resources, "current", side_effect=lambda *_: list(current)),
                patch.object(resources, "change_verified", side_effect=change),
                patch("compatibility_utils.fetch_home_assistant_version", return_value="2026.9.0") as core_version,
            ):
                core_version.return_value = "2026.8.9"
                with patch.object(manager, "download") as download:
                    with self.assertRaisesRegex(ValueError, r"requiere Core 2026\.9\.0"):
                        ops.execute(ops.review("install", "mushroom", "ui_manager"))
                    download.assert_not_called()
                self.assertEqual(path.read_bytes(), b"previous")
                self.assertEqual(current, [])
                ops.transaction.recover(ops.transaction.recovery_review(), "rollback")
                core_version.return_value = "2026.9.0"
                with self.assertRaisesRegex(ValueError, "Huella de descarga"):
                    ops.execute(ops.review("install", "mushroom", "ui_manager"))
                self.assertEqual(path.read_bytes(), b"previous")
                self.assertTrue(ops.transaction.status())
                ops.transaction.recover(ops.transaction.recovery_review(), "rollback")
                approved["sha256"] = hashlib.sha256(b"fixture").hexdigest()
                with patch.object(ops, "catalog", return_value=items):
                    ops.execute(ops.review("install", "mushroom", "ui_manager"))
                self.assertEqual(path.read_bytes(), b"fixture")
                self.assertEqual(len(current), 1)
                self.assertFalse(ops.transaction.status())


if __name__ == "__main__":
    unittest.main()
