import dataclasses
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui_manager_alpha"))
import component_manager as manager


class InstallTests(unittest.TestCase):
    def test_catalog_and_frontend_hash_gate(self):
        _, entries = manager.load_catalog(Path(__file__).resolve().parents[1] / "ui_manager_alpha/components.json")
        self.assertEqual(len(entries), 6)
        approved = next(entry for entry in entries if entry.component_id == "mushroom")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = root / "results.tsv"
            path = root / "www/ui-components/mushroom/mushroom.js"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"previous")
            def fake_download(url, destination):
                self.assertEqual(url, approved.url)
                destination.write_bytes(b"fixture")
                return True
            with patch.object(manager, "CONFIG_ROOT", root), patch.object(manager, "download", side_effect=fake_download), patch.object(manager, "register_resource", return_value=True):
                self.assertFalse(manager.install_frontend(approved, results))
                self.assertEqual(path.read_bytes(), b"previous")
                approved_fixture = dataclasses.replace(approved, sha256=hashlib.sha256(b"fixture").hexdigest())
                self.assertTrue(manager.install_frontend(approved_fixture, results))
                self.assertEqual(path.read_bytes(), b"fixture")


if __name__ == "__main__":
    unittest.main()
