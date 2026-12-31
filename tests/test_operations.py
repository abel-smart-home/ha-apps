import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui_manager"))
import operations as ops
import web as web


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.patcher = patch.object(ops, "ROOT", self.root)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        preference_patch = patch.object(ops.preferences, "effective", return_value=dict(ops.preferences.DEFAULTS))
        preference_patch.start()
        self.addCleanup(preference_patch.stop)
        self.item = ops.component("smart_entity_timer")
        self.path = ops.known_paths(self.item)["compartida"]
        self.path.mkdir(parents=True)
        self.write_manifest(self.path, "9.1")
        (self.path / "main.py").write_text("old")
        self.other = self.root / "custom_components/other"
        self.other.mkdir()
        (self.other / "keep").write_text("unrelated")

    def write_manifest(self, path, version):
        (path / "manifest.json").write_text(json.dumps({"domain": "smart_entity_timer", "version": version}))

    def test_inspect_detected_and_catalog(self):
        data = ops.inspect(self.item, "compartida")
        self.assertEqual(data["versión detectada"], "9.1")
        self.assertEqual(data["versión aprobada"], self.item["version"])
        self.assertTrue(data["instalado"])
        self.assertIn("compartida", data["origen"])

    def test_confirm_remove_and_restore(self):
        plan = ops.review("remove", self.item["id"], "compartida")
        token = web.create_pending(plan)
        self.assertTrue(self.path.exists())
        result = web.confirm(token)
        self.assertIn("Respaldo verificado", result)
        self.assertFalse(self.path.exists())
        self.assertEqual((self.other / "keep").read_text(), "unrelated")
        with self.assertRaises(ValueError):
            web.confirm(token)
        name, label = next(ops.available_backups(self.item))
        self.assertIn("9.1", label)
        restore = ops.review("restore", self.item["id"], "compartida", name)
        ops.execute(restore)
        self.assertEqual((self.path / "main.py").read_text(), "old")

    def test_existing_legacy_restore_and_safety_backup(self):
        legacy = ops.backup_root(self.item) / "20000101-000000"
        legacy.mkdir(parents=True)
        self.write_manifest(legacy, "8.0")
        (legacy / "main.py").write_text("legacy")
        plan = ops.review("restore", self.item["id"], "compartida", legacy.name)
        self.assertEqual(plan["fecha"], "desconocida")
        self.assertEqual(plan["clasificación"], "UNKNOWN")
        ops.execute(plan)
        self.assertEqual((self.path / "main.py").read_text(), "legacy")
        self.assertEqual(len(list(ops.available_backups(self.item))), 2)

    def test_changed_before_confirm(self):
        plan = ops.review("remove", self.item["id"], "compartida")
        (self.path / "main.py").write_text("changed")
        with self.assertRaisesRegex(ValueError, "estado cambió"):
            ops.execute(plan)
        self.assertTrue(self.path.exists())

    def test_backup_failure_does_not_remove(self):
        plan = ops.review("remove", self.item["id"], "compartida")
        with patch.object(ops.durable, "copy_verified", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                ops.execute(plan)
        self.assertTrue(self.path.exists())
        self.assertTrue(ops.transaction.status())

    def test_wrong_domain_backup_rejected(self):
        bad = ops.backup_root(self.item) / "20000101-000000"
        bad.mkdir(parents=True)
        (bad / "manifest.json").write_text('{"domain":"other","version":"1"}')
        self.assertEqual(list(ops.available_backups(self.item)), [])
        with self.assertRaises(ValueError):
            ops.validated_backup(self.item, "../other")

    def test_card_only_selected_copy_removed(self):
        card = ops.component("mushroom")
        paths = ops.known_paths(card)
        for file in paths.values():
            file.parent.mkdir(parents=True)
            file.write_text("card")
        with patch.object(ops, "resource_review", return_value={"estado": "no comprobado"}):
            plan = ops.review("remove", "mushroom", "ui_manager")
            self.assertIn("no comprobado", str(plan))
            ops.execute(plan)
        self.assertFalse(paths["ui_manager"].exists())
        self.assertTrue(paths["hacs"].exists())
        self.assertTrue(list((self.root / "ui-manager/card-backups").rglob("*.js")))

    def test_path_traversal_and_symlink(self):
        with self.assertRaises(ValueError):
            ops.safe_path(self.root / ".." / "other")
        link = self.path / "link"
        try:
            link.symlink_to(self.other, target_is_directory=True)
        except OSError:
            self.skipTest("Sistema no permite crear enlaces simbólicos")
        with self.assertRaises(ValueError):
            ops.snapshot(self.path)

    def test_ui_and_csrf(self):
        page = web.home()
        for item in ops.catalog():
            self.assertIn(item["name"], page)
        with self.assertRaises(ValueError):
            web.handle({"action": "remove"})
        content = web.handle({"action": "remove", "key": self.item["id"], "source": "compartida", "csrf": web.CSRF})
        self.assertIn("Confirmar operación", content)
        self.assertTrue(self.path.exists())

    def test_cancel_invalidates_token_and_leaves_files_intact(self):
        before = ops.snapshot(self.path)
        fields = {"action": "remove", "key": self.item["id"], "source": "compartida", "csrf": web.CSRF}
        old_tokens = set(web.PENDING)
        review = web.handle(fields)
        token, = set(web.PENDING) - old_tokens
        self.assertIn('name="action" value="cancel"', review)
        self.assertIn(token, review)
        cancelled = web.handle({"action": "cancel", "token": token, "csrf": web.CSRF})
        self.assertIn("Operación cancelada", cancelled)
        with self.assertRaisesRegex(ValueError, "caducada o ya utilizada"):
            web.handle({"action": "confirm", "token": token, "csrf": web.CSRF})
        self.assertEqual(ops.snapshot(self.path), before)

    def test_install_uses_only_selected_options(self):
        old_options = {c["option"]: True for c in ops.catalog()}
        old_options.update({"restore_backup_enabled": True, "local_inventory_enabled": True,
                            "minimum_free_space_mb": 450, "max_integration_backups": 12})
        with patch.object(ops.preferences, "effective", return_value=ops.preferences.validated(old_options)), patch.object(ops, "run_script", return_value=(1, "preflight failed")) as run:
            plan = ops.review("install", self.item["id"], "compartida")
            with self.assertRaisesRegex(ValueError, "bloqueó"):
                ops.execute(plan)
        options = run.call_args.args[2]
        for item in ops.catalog():
            self.assertEqual(options[item["option"]], item["id"] == self.item["id"])
        self.assertEqual(options["minimum_free_space_mb"], 450)
        self.assertEqual(options["max_integration_backups"], 12)
        self.assertNotIn("restore_backup_enabled", options)
        self.assertNotIn("local_inventory_enabled", options)


if __name__ == "__main__":
    unittest.main()
