import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
import signal
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack

APP = Path(__file__).resolve().parents[1] / "ui_manager"
sys.path.insert(0, str(APP))
import component_manager as manager
import operations as ops
import preferences
import transaction as tx
import durable as fs
import register_resource as resources
import web


def interrupt_move(source, target, match):
    real = fs.rename_exclusive
    def effect(a, b):
        real(a, b)
        if match(a, b):
            raise OSError("injected interruption after rename")
    return patch.object(fs, "rename_exclusive", side_effect=effect)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(ops, "ROOT", self.root))
        self.stack.enter_context(patch.object(preferences, "effective", return_value=dict(preferences.DEFAULTS)))
        self.stack.enter_context(patch.object(ops, "run_script", return_value=(0, "diagnostic OK")))
        self.stack.enter_context(patch("compatibility_utils.fetch_home_assistant_version", return_value="2026.12.2"))
        self.item = ops.component("smart_entity_timer")
        self.path = ops.known_paths(self.item)["compartida"]
        self.path.mkdir(parents=True)
        self.put_tree(self.path, "9.1", "old")
        self.other = self.root / "custom_components/other"
        self.other.mkdir()
        (self.other / "unrelated").write_text("preserve", encoding="utf-8")
        self.original = ops.snapshot(self.path)
        self.current_resources = []
        self.stack.enter_context(patch.object(ops, "resource_review", side_effect=lambda *_: {"recursos encontrados": list(self.current_resources)}))
        self.stack.enter_context(patch.object(resources, "current", side_effect=lambda *_: list(self.current_resources)))

        def resource_change(base, expected, desired):
            self.assertEqual(expected, self.current_resources)
            self.current_resources[:] = [{**entry, "id": entry["id"] or "fixture-resource"} for entry in desired]
            return list(self.current_resources)
        self.stack.enter_context(patch.object(resources, "change_verified", side_effect=resource_change))

    def put_tree(self, path, version, data):
        path.mkdir(parents=True, exist_ok=True)
        (path / "manifest.json").write_text(json.dumps({"domain": "smart_entity_timer", "version": version}), encoding="utf-8")
        (path / "data.py").write_text(data, encoding="utf-8")
        (path / "keep").write_text("exact", encoding="utf-8")

    def old_backup(self):
        path = ops.backup_root(self.item) / "20000101-000000"
        self.put_tree(path, "8.0", "older")
        return path

    def verify_other(self):
        self.assertEqual((self.other / "unrelated").read_text(encoding="utf-8"), "preserve")

    def perform_remove_cut(self):
        with interrupt_move(None, None, lambda a, b: a == self.path):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertFalse(self.path.exists())
        self.assertTrue(tx.status())
        self.assertTrue(tx.backup_valid(tx.read()))

    def removal_ready_to_close(self):
        record = tx.begin(ops.review("remove", self.item["id"], "compartida"))
        tx.prepare(record)
        tx.prepare_backup(record)
        tx.apply(record)
        tx.cleanup(record)
        self.assertFalse(self.path.exists())
        self.assertTrue(tx.backup_valid(record))
        return record, tx.role_paths(record)

    def assert_def141_blocked(self, record, paths):
        with self.assertRaisesRegex(ValueError, "Respaldo obligatorio"):
            tx.close(record)
        self.assertTrue(tx.pending_path().exists())
        self.assertFalse(paths["report"].exists())
        self.assertNotIn("complete", tx.recovery_review()["opciones"])

    def test_DEF141_01_missing_mandatory_backup_before_close(self):
        record, paths = self.removal_ready_to_close()
        fs.remove_verified(paths["backup"], ops.snapshot(paths["backup"]))
        self.assert_def141_blocked(record, paths)

    def test_DEF141_01_modified_mandatory_backup(self):
        record, paths = self.removal_ready_to_close()
        (paths["backup"] / "data.py").write_text("external modification")
        self.assert_def141_blocked(record, paths)
        self.assertEqual((paths["backup"] / "data.py").read_text(), "external modification")

    def test_DEF141_01_missing_or_invalid_metadata(self):
        record, paths = self.removal_ready_to_close()
        metadata = paths["backup_meta"]
        original = metadata.read_bytes()
        metadata.unlink()
        self.assert_def141_blocked(record, paths)
        metadata.write_bytes(b"{invalid")
        self.assert_def141_blocked(record, paths)
        self.assertEqual(metadata.read_bytes(), b"{invalid")
        metadata.write_bytes(original)
        self.assertIn("Resultado: completed", tx.close(record))
        self.assertFalse(tx.pending_path().exists())

    def test_DEF141_01_backup_lost_after_report_publication(self):
        record, paths = self.removal_ready_to_close()
        real = fs.write_atomic
        def lose_backup(path, data, **kw):
            real(path, data, **kw)
            if path == paths["report"]:
                fs.remove_verified(paths["backup"], ops.snapshot(paths["backup"]))
        with patch.object(fs, "write_atomic", side_effect=lose_backup):
            self.assert_def141_blocked(record, paths)
        evidence = list(paths["report"].parent.glob(f".{paths['report'].name}.*.no-confirmado"))
        self.assertEqual(len(evidence), 1)
        self.assertIn("resultado no está confirmado", evidence[0].read_text(encoding="utf-8"))

    def test_DEF141_01_backup_lost_at_closed_checkpoint(self):
        record, paths = self.removal_ready_to_close()
        real = fs.write_atomic
        def lose_backup(path, data, **kw):
            real(path, data, **kw)
            if path == tx.pending_path() and json.loads(data)["phase"] == "CLOSED":
                fs.remove_verified(paths["backup"], ops.snapshot(paths["backup"]))
        with patch.object(fs, "write_atomic", side_effect=lose_backup):
            self.assert_def141_blocked(record, paths)
        self.assertEqual(tx.read()["phase"], "REPORT")
        self.assertIn("reporte no confirmado conservado", tx.read()["step"])

    def test_DEF141_01_rollback_without_new_backup(self):
        record = tx.begin(ops.review("remove", self.item["id"], "compartida"))
        tx.prepare(record)
        self.assertFalse(tx.backup_valid(record))
        self.assertFalse(tx.role_paths(record)["backup"].exists())
        result = self.recover("rollback")
        self.assertIn("Resultado: rolled_back", result)
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_DEF141_01_clean_install_needs_no_prior_backup(self):
        self.path.rename(self.path.with_name("saved-test-fixture"))
        item = self.integration_download()
        result = ops.execute(ops.review("install", item["id"], "compartida"))
        self.assertIn("Resultado: completed", result)
        self.assertEqual(ops.calculate_tree_sha256(self.path), item["sha256"])
        self.assertFalse(tx.pending_path().exists())

    def test_UX141_01_recovery_summary_and_explicit_confirmation(self):
        self.perform_remove_cut()
        journal = tx.pending_path().read_bytes()
        page = web.handle({"action": "recovery", "csrf": web.CSRF})
        for label in ("Smart Entity Timer", "Eliminación", "Instalación actual", "Copia anterior",
                      "Publicado y verificado", "Restaurar estado anterior", "Completar eliminación"):
            self.assertIn(label, page)
        self.assertIn("<details><summary>Detalles técnicos</summary><pre>", page)
        self.assertNotIn("<details open", page)
        self.assertLess(page.index("Alternativas disponibles"), page.index("Detalles técnicos"))
        confirmation = web.handle({"action": "recovery-review", "choice": "complete", "csrf": web.CSRF})
        self.assertIn("Completar eliminación", confirmation)
        self.assertIn("Confirmar recuperación", confirmation)
        token = next(reversed(web.PENDING))
        web.handle({"action": "cancel", "token": token, "csrf": web.CSRF})
        with self.assertRaisesRegex(ValueError, "caducada"):
            web.confirm(token)
        self.assertEqual(tx.pending_path().read_bytes(), journal)

    def test_UX141_01_complete_labels_and_technical_details(self):
        self.perform_remove_cut()
        plan = tx.recovery_review()
        for action, installed, expected in (("install", False, "Completar instalación"),
                                            ("install", True, "Completar actualización"),
                                            ("remove", True, "Completar eliminación"),
                                            ("restore", True, "Completar restauración")):
            with self.subTest(action=action, installed=installed):
                current = {**plan, "acción": action, "existía instalación": installed}
                page = web.recovery_screen(current)
                self.assertIn(expected, page)
                self.assertIn("<summary>Detalles técnicos</summary>", page)
        current = {**plan, "opciones": [], "estado respaldo": "Publicado, pero no verificable"}
        page = web.recovery_screen(current)
        self.assertIn("No hay una alternativa segura disponible", page)
        self.assertNotIn('name="choice"', page)
        self.assertIn("No verificable".casefold(), page.casefold())

    def test_UX141_01_lovelace_resource_and_unavailable_state(self):
        self.perform_remove_cut()
        plan = tx.recovery_review()
        resource = {"id": "fixture", "url": "/local/test.js?<script>", "type": "module"}
        plan.update({"recursos previstos": {"ruta": "/local/test.js", "antes": [resource], "después": []},
                     "recurso": None, "recursos no disponibles": True})
        page = web.recovery_screen(plan)
        self.assertIn("Recursos Lovelace", page)
        self.assertIn("Core no respondió", page)
        self.assertIn("/local/test.js?&lt;script&gt;", page)
        self.assertNotIn("<script>", page)

    def recover(self, choice):
        review = tx.recovery_review()
        self.assertIn(choice, review["opciones"])
        result = tx.recover(review, choice)
        self.assertFalse(tx.status())
        self.verify_other()
        return result

    def integration_download(self):
        items = ops.catalog()
        item = next(x for x in items if x["id"] == self.item["id"])
        tree = self.root / "test-fixture"
        self.put_tree(tree, item["version"], "approved")
        item["sha256"] = ops.calculate_tree_sha256(tree)
        def download(url, target):
            self.assertEqual(url, item["url"])
            with zipfile.ZipFile(target, "w") as archive:
                for p in tree.iterdir():
                    archive.write(p, p.name)
            return True
        self.stack.enter_context(patch.object(ops, "catalog", return_value=items))
        self.stack.enter_context(patch.object(manager, "download", side_effect=download))
        return item

    def test_R01_download_failure_clean_install(self):
        self.path.rename(self.path.with_name("saved-test-fixture"))
        with patch.object(manager, "download", return_value=False):
            with self.assertRaisesRegex(ValueError, "descarga"):
                ops.execute(ops.review("install", self.item["id"], "compartida"))
        self.assertFalse(self.path.exists())
        self.recover("rollback")
        self.assertFalse(self.path.exists())

    def test_R02_R14_partial_backup_and_ENOSPC(self):
        original_copy = fs.copy_verified
        def partial(source, target, expected):
            if "backup" in target.name:
                target.mkdir(parents=True)
                (target / "partial").write_bytes(b"partial")
                raise OSError("ENOSPC")
            original_copy(source, target, expected)
        with patch.object(fs, "copy_verified", side_effect=partial):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.assertEqual(list(ops.available_backups(self.item)), [])
        self.recover("rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R03_metadata_published_before_tree(self):
        real = fs.write_atomic
        def interrupted(path, data, **kw):
            real(path, data, **kw)
            if path.parent.name == self.item["integration_id"] and path.suffix == ".json":
                raise OSError("metadata published; interrupted")
        with patch.object(fs, "write_atomic", side_effect=interrupted):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.assertEqual(list(ops.available_backups(self.item)), [])
        self.recover("rollback")

    def test_R04_update_complete_after_first_rename(self):
        item = self.integration_download()
        with interrupt_move(None, None, lambda a, b: a == self.path):
            with self.assertRaises(OSError):
                ops.execute(ops.review("install", item["id"], "compartida"))
        self.assertFalse(self.path.exists())
        self.recover("complete")
        self.assertEqual(ops.calculate_tree_sha256(self.path), item["sha256"])

    def test_R05_remove_complete_with_confirmed_backup(self):
        self.perform_remove_cut()
        result = self.recover("complete")
        self.assertIn("Retirado", result)
        self.assertFalse(self.path.exists())

    def test_R05_R21_remove_rollback(self):
        self.perform_remove_cut()
        result = self.recover("rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.assertIn("Fase interrumpida", result)
        self.assertNotIn("Se retirarán solo los archivos enumerados", result)

    def test_R06_restore_complete_after_first_rename(self):
        old = self.old_backup()
        expected = ops.snapshot(old)
        with interrupt_move(None, None, lambda a, b: a == self.path):
            with self.assertRaises(OSError):
                ops.execute(ops.review("restore", self.item["id"], "compartida", old.name))
        self.recover("complete")
        self.assertEqual(ops.snapshot(self.path), expected)

    def test_R06_restore_rollback_after_activation(self):
        old = self.old_backup()
        with interrupt_move(None, None, lambda a, b: b == self.path):
            with self.assertRaises(OSError):
                ops.execute(ops.review("restore", self.item["id"], "compartida", old.name))
        self.recover("rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R07_card_marker_interrupted(self):
        items = ops.catalog()
        card = next(c for c in items if c["id"] == "mushroom")
        path = ops.known_paths(card)["ui_manager"]
        path.parent.mkdir(parents=True)
        path.write_bytes(b"old")
        marker = path.parent / "version"
        marker.write_bytes(b"0.0\n")
        card["sha256"] = hashlib.sha256(b"new").hexdigest()
        def download(_, target):
            target.write_bytes(b"new")
            return True
        with patch.object(ops, "catalog", return_value=items), patch.object(manager, "download", side_effect=download), \
                interrupt_move(None, None, lambda a, b: b == path):
            with self.assertRaises(OSError):
                ops.execute(ops.review("install", "mushroom", "ui_manager"))
            self.assertEqual(path.read_bytes(), b"new")
            self.assertEqual(marker.read_bytes(), b"0.0\n")
        with patch.object(ops, "catalog", return_value=items):
            self.recover("rollback")
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual(marker.read_bytes(), b"0.0\n")

    def test_R08_marker_failure_and_resume(self):
        item = self.integration_download()
        marker = self.root / "ui-manager/state/smart_entity_timer.version"
        marker.parent.mkdir(parents=True)
        marker.write_text("old")
        with interrupt_move(None, None, lambda a, b: a == marker):
            with self.assertRaises(OSError):
                ops.execute(ops.review("install", item["id"], "compartida"))
        self.recover("complete")
        self.assertEqual(marker.read_text().strip(), item["version"])
        self.assertEqual(ops.calculate_tree_sha256(self.path), item["sha256"])

    def test_R10_partial_cleanup(self):
        real = fs.remove_verified
        def partial(path, *args, **kw):
            if ".ui-manager-previous-" in path.name:
                (path / "keep").unlink()
                raise OSError("interrupted cleaning")
            real(path, *args, **kw)
        with patch.object(fs, "remove_verified", side_effect=partial):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertTrue(tx.backup_valid(tx.read()))
        self.recover("complete")

    def test_R11_retention_interruption_no_new_pruning_during_recovery(self):
        item = self.integration_download()
        self.old_backup()
        self.put_tree(ops.backup_root(item) / "20010101-000000", "8.1", "another")
        with patch.object(preferences, "effective", return_value={"minimum_free_space_mb": 50, "max_integration_backups": 1}):
            with interrupt_move(None, None, lambda a, b: ".ui-manager-prune-" in b.name):
                with self.assertRaises(OSError):
                    ops.execute(ops.review("install", item["id"], "compartida"))
        record = tx.read()
        self.assertEqual(len(record["retention_started"]), 1)
        self.assertTrue(tx.backup_valid(record))
        self.recover("complete")
        untouched = {"20000101-000000", "20010101-000000"} - set(record["retention_started"])
        self.assertTrue(all((ops.backup_root(item) / name).exists() for name in untouched))

    def test_R12_report_written_before_interruption(self):
        real = fs.write_atomic
        def interrupted(path, data, **kw):
            real(path, data, **kw)
            if path.parent.name == "operation-reports":
                raise OSError("report written")
        with patch.object(fs, "write_atomic", side_effect=interrupted):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        reports = list((self.root / "ui-manager/operation-reports").glob("*.txt"))
        self.assertEqual(len(reports), 1)
        original = reports[0].read_bytes()
        self.recover("complete")
        self.assertEqual(reports[0].read_bytes(), original)
        self.assertEqual(len(list(reports[0].parent.glob("*.txt"))), 1)

    def test_R13_journal_replaced_but_fsync_failed(self):
        real = fs.write_atomic
        def interrupted(path, data, **kw):
            real(path, data, **kw)
            if path.name == "pending.json" and "preparar archivos" in data.decode():
                raise OSError("unable to confirm fsync")
        with patch.object(fs, "write_atomic", side_effect=interrupted):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertIn("preparar archivos", tx.read()["step"])
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.recover("rollback")

    def test_R15_rename_error_before_change(self):
        real = fs.rename_exclusive
        def failure(a, b):
            if a == self.path:
                raise OSError("EXDEV")
            real(a, b)
        with patch.object(fs, "rename_exclusive", side_effect=failure):
            with self.assertRaises(OSError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.recover("rollback")

    def test_R17_abrupt_child_death_after_rename(self):
        result = subprocess.run([sys.executable, __file__, "--crash", str(self.root)], check=False)
        expected = -signal.SIGKILL if os.name == "posix" else 75
        self.assertEqual(result.returncode, expected)
        self.assertFalse(self.path.exists())
        self.assertTrue(tx.backup_valid(tx.read()))
        self.recover("rollback")

    def test_R19_repeated_start_is_inert(self):
        self.perform_remove_cut()
        before = fs.snapshot(self.root)
        for _ in range(3):
            self.assertTrue(tx.status())
            tx.recovery_review()
        self.assertEqual(fs.snapshot(self.root), before)

    def test_R20_interruption_during_rollback(self):
        self.perform_remove_cut()
        with interrupt_move(None, None, lambda a, b: b == self.path):
            with self.assertRaises(OSError):
                tx.recover(tx.recovery_review(), "rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.recover("rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R22_missing_backup_previous_available(self):
        self.perform_remove_cut()
        record = tx.read()
        paths = tx.role_paths(record)
        fs.remove_verified(paths["backup"], ops.snapshot(paths["backup"]))
        self.recover("rollback")
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R23_missing_backup_and_previous(self):
        self.perform_remove_cut()
        paths = tx.role_paths(tx.read())
        for key in ("backup", "active_previous"):
            fs.remove_verified(paths[key], ops.snapshot(paths[key]))
        review = tx.recovery_review()
        self.assertEqual(review["opciones"], [])
        self.assertTrue(tx.status())
        self.verify_other()

    def test_R24_invalid_record(self):
        tx.directory().mkdir(parents=True)
        tx.pending_path().write_text('{"schema":1,"plan":{"ruta":"/outside"}}')
        self.assertTrue(tx.status())
        with self.assertRaises(ValueError):
            tx.recovery_review()
        with self.assertRaises(ValueError):
            ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R25_historical_leftover(self):
        orphan = self.path.with_name(self.path.name + ".ui_manager_previous")
        orphan.mkdir()
        (orphan / "data").write_text("preserve")
        self.assertTrue(tx.status())
        with self.assertRaises(ValueError):
            ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertTrue(orphan.exists())

    def test_R25_historical_card_stage(self):
        card = ops.component("mushroom")
        path = ops.known_paths(card)["ui_manager"]
        path.parent.mkdir(parents=True)
        leftover = path.with_name("." + path.name + ".ui-manager.old123")
        leftover.write_bytes(b"partial")
        self.assertIn(str(leftover), tx.status()["rutas"])
        self.assertEqual(leftover.read_bytes(), b"partial")

    def test_R26_recovery_cancel_expiry_and_single_use(self):
        self.perform_remove_cut()
        plan = tx.recovery_review()
        token = web.create_pending({"recuperación": plan, "elección": "rollback"})
        web.cancel(token)
        with self.assertRaisesRegex(ValueError, "caducada"):
            web.confirm(token)
        token = web.create_pending({"recuperación": plan, "elección": "rollback"})
        web.PENDING[token] = (-1, web.PENDING[token][1])
        with self.assertRaisesRegex(ValueError, "caducada"):
            web.confirm(token)
        self.assertFalse(self.path.exists())
        token = web.create_pending({"recuperación": plan, "elección": "rollback"})
        web.confirm(token)
        with self.assertRaisesRegex(ValueError, "caducada"):
            web.confirm(token)
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R27_insufficient_space(self):
        with patch.object(ops, "check_space", side_effect=ValueError("espacio")):
            with self.assertRaises(ValueError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.recover("rollback")

    def test_R28_new_operation_blocked(self):
        self.perform_remove_cut()
        with self.assertRaises(ValueError):
            web.handle({"action": "install", "key": self.item["id"], "source": "compartida", "csrf": web.CSRF})
        self.assertIn("Operación pendiente", web.home())

    def test_R29_bounded_journal(self):
        with patch.object(tx, "MAX_RECORD", 30):
            with self.assertRaises(ValueError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertFalse(tx.pending_path().exists())
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_R29_report_capacity_reserved_before_mutation(self):
        references = {"posibles referencias": [
            "/config/.storage/lovelace." + str(i).zfill(5) + "a" * 180
            for i in range(1300)
        ]}
        with patch.object(ops, "reference_review", return_value=references):
            plan = ops.review("remove", self.item["id"], "compartida")
            with self.assertRaisesRegex(ValueError, "capacidad"):
                ops.execute(plan)
        self.assertFalse(tx.pending_path().exists())
        self.assertEqual(ops.snapshot(self.path), self.original)
        self.assertEqual(list(ops.available_backups(self.item)), [])

    def test_large_spook_journal_preserves_complete_snapshots(self):
        item = ops.component("spook")
        path = ops.known_paths(item)["compartida"]
        path.mkdir()
        (path / "manifest.json").write_text('{"domain":"spook","version":"6.2.1"}')
        plan = ops.review("remove", "spook", "compartida")
        snapshot = [[".", "dir", 0, "", 0o755]] + [
            [f"studio/editor/static/{index:04d}.js", "file", 1, "a" * 64, 0o644]
            for index in range(3500)
        ]
        plan["archivos actuales"] = snapshot
        record = tx.begin(plan)
        record["backup_manifest"] = snapshot
        tx.write(record, "respaldo previsto")
        self.assertGreater(tx.pending_path().stat().st_size, 256 * 1024)
        restored = tx.read()
        self.assertEqual(restored["plan"]["archivos actuales"], snapshot)
        self.assertEqual(restored["backup_manifest"], snapshot)
        journal = tx.pending_path().read_bytes() + b" "
        tx.pending_path().write_bytes(journal)
        with self.assertRaisesRegex(ValueError, "persistido cambió"):
            tx.write(restored, "actualizar")
        self.assertEqual(tx.pending_path().read_bytes(), journal)

    def test_previous_alpha_card_journal_uses_reviewed_catalog_version(self):
        item = ops.component("mushroom")
        previous = dict(
            item, version="5.4.0",
            url="https://github.com/piitaya/lovelace-mushroom/releases/download/v5.4.0/mushroom.js",
            sha256="f8bf43b55625bdd9214c79436c337901349fe5cac247b53a87d183165b65c680",
        )
        del previous["min_home_assistant"]
        plan = ops.review("install", "mushroom", "ui_manager")
        plan["catálogo"] = ops.fingerprint(previous)
        tx.begin(plan)
        record = tx.read()
        self.assertEqual(tx.resource_plan(record)[2][0]["url"], previous["resource_url"] + "?v=5.4.0")
        review = tx.recovery_review()
        self.assertEqual(review["opciones"], ["rollback"])
        self.assertIn("Resultado: rolled_back", tx.recover(review, "rollback"))
        self.assertIsNone(tx.status())

    def test_unknown_catalog_journal_is_preserved(self):
        plan = ops.review("remove", self.item["id"], "compartida")
        plan["catálogo"] = "0" * 64
        tx.begin(plan)
        journal = tx.pending_path().read_bytes()
        with self.assertRaisesRegex(ValueError, "Expediente pendiente no verificable"):
            tx.read()
        self.assertTrue(tx.status())
        self.assertEqual(tx.pending_path().read_bytes(), journal)

    def test_C02_changed_origin_before_copy(self):
        real = fs.copy_verified
        def changed(source, target, expected):
            (source / "data.py").write_text("external")
            real(source, target, expected)
        with patch.object(fs, "copy_verified", side_effect=changed):
            with self.assertRaises(ValueError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        self.assertEqual((self.path / "data.py").read_text(), "external")
        self.assertEqual(tx.recovery_review()["opciones"], [])

    def test_C03_destination_appears(self):
        a, b = self.root / "a", self.root / "b"
        a.write_bytes(b"from")
        b.write_bytes(b"external")
        with self.assertRaises(OSError):
            fs.rename_exclusive(a, b)
        self.assertEqual(a.read_bytes(), b"from")
        self.assertEqual(b.read_bytes(), b"external")

    def test_C04_source_changed_just_before_move(self):
        real = fs.rename_exclusive
        def changed(a, b):
            if a == self.path:
                (a / "data.py").write_text("external")
            real(a, b)
        with patch.object(fs, "rename_exclusive", side_effect=changed):
            with self.assertRaises(ValueError):
                ops.execute(ops.review("remove", self.item["id"], "compartida"))
        previous = tx.role_paths(tx.read())["active_previous"]
        self.assertEqual((previous / "data.py").read_text(), "external")
        self.assertTrue(tx.status())
        self.assertEqual(tx.recovery_review()["opciones"], [])

    def test_C05_hardlink_rejected(self):
        try:
            os.link(self.other / "unrelated", self.path / "link")
        except OSError:
            self.skipTest("El entorno local no permite crear enlaces duros")
        with self.assertRaises(ValueError):
            ops.review("remove", self.item["id"], "compartida")
        self.verify_other()

    def test_C05_nested_mount_rejected(self):
        for mount in (self.path, self.path / "nested" / "mounted"):
            with self.subTest(mount=mount):
                with patch.object(ops, "linux_mountpoints", return_value={self.root, mount}):
                    with self.assertRaisesRegex(ValueError, "Montaje anidado"):
                        ops.review("remove", self.item["id"], "compartida")
        self.assertEqual(ops.snapshot(self.path), self.original)

    def test_C06_recovery_changes_between_review_and_confirmation(self):
        self.perform_remove_cut()
        review = tx.recovery_review()
        self.put_tree(self.path, "new", "external")
        with self.assertRaises(ValueError):
            tx.recover(review, "rollback")
        self.assertEqual((self.path / "data.py").read_text(), "external")
        self.assertEqual(tx.recovery_review()["opciones"], [])

    def test_C07_extra_file_in_cleanup(self):
        self.perform_remove_cut()
        previous = tx.role_paths(tx.read())["active_previous"]
        (previous / "unrelated-created").write_text("external")
        with self.assertRaises(ValueError):
            tx.recover(tx.recovery_review(), "complete")
        self.assertEqual((previous / "unrelated-created").read_text(), "external")

    def test_C11_catalog_change_blocks_recovery(self):
        self.perform_remove_cut()
        items = ops.catalog()
        next(i for i in items if i["id"] == self.item["id"])["version"] = "99.0"
        with patch.object(ops, "catalog", return_value=items):
            self.assertTrue(tx.status())
            with self.assertRaises(ValueError):
                tx.recovery_review()

    def test_C10_unavailable_resources_no_yaml_or_storage_edit(self):
        card = ops.component("mushroom")
        path = ops.known_paths(card)["ui_manager"]
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fixture")
        yaml = self.root / "ui-lovelace.yaml"
        yaml.write_text("resources: []")
        storage = self.root / ".storage/lovelace_resources"
        storage.parent.mkdir()
        storage.write_text("unrelated")
        with patch.object(ops, "resource_review", return_value={"estado": "no comprobado"}), \
                patch.object(resources, "change_verified") as effect:
            ops.execute(ops.review("remove", "mushroom", "ui_manager"))
        effect.assert_not_called()
        self.assertEqual(yaml.read_text(), "resources: []")
        self.assertEqual(storage.read_text(), "unrelated")

    def resource_card(self, source="ui_manager"):
        card = ops.component("mushroom")
        path = ops.known_paths(card)[source]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"original card")
        return card, path

    def prepare_card_recovery(self, action, source="ui_manager"):
        record = tx.begin(ops.review(action, "mushroom", source))
        tx.prepare(record)
        tx.prepare_backup(record)
        return record

    def test_DEF141_02_yaml_without_id_remove_and_update(self):
        card, path = self.resource_card()
        marker = path.parent / "version"
        marker.write_bytes(b"old\n")
        yaml = self.root / "configuration.yaml"
        yaml.write_text("lovelace:\n  resource_mode: yaml\n")
        storage = self.root / ".storage/lovelace_resources"
        storage.parent.mkdir()
        storage.write_bytes(b"unrelated storage")
        other = path.parent / "unrelated.js"
        other.write_bytes(b"other card")
        original = {p: ops.snapshot(p) for p in (path, marker, yaml, storage, other)}
        self.current_resources[:] = [{"url": card["resource_url"], "type": "module"}]
        items = ops.catalog()
        next(i for i in items if i["id"] == card["id"])["sha256"] = hashlib.sha256(b"downloaded").hexdigest()

        def download(_, target):
            target.write_bytes(b"downloaded")
            return True

        with patch.object(ops, "catalog", return_value=items), patch.object(manager, "download", side_effect=download), \
                patch.object(resources, "change_verified") as effect:
            for action in ("remove", "install"):
                with self.subTest(action=action):
                    with self.assertRaisesRegex(ValueError, "Recurso sin identificador"):
                        ops.execute(ops.review(action, card["id"], "ui_manager"))
                    record = tx.read()
                    journal = tx.pending_path().read_bytes()
                    backup = tx.role_paths(record)["backup"]
                    backup_before = ops.snapshot(backup)
                    self.assertTrue(tx.backup_valid(record))
                    review = tx.recovery_review()
                    self.assertEqual(review["opciones"], ["rollback"])
                    self.assertEqual(review["error planificación recursos"], "Recurso sin identificador")
                    page = web.handle({"action": "recovery", "csrf": web.CSRF})
                    self.assertIn("No se puede completar la operación: Recurso sin identificador", page)
                    self.assertIn("Restaurar estado anterior", page)
                    self.assertNotIn('name="choice" value="complete"', page)
                    with self.assertRaisesRegex(ValueError, "ya no está disponible"):
                        web.handle({"action": "recovery-review", "choice": "complete", "csrf": web.CSRF})
                    legacy_review = dict(review)
                    del legacy_review["error planificación recursos"]
                    legacy_review["opciones"] = ["rollback", "complete"]
                    token = web.create_pending({"recuperación": legacy_review, "elección": "complete"})
                    with self.assertRaisesRegex(ValueError, "vuelve a revisar"):
                        web.confirm(token)
                    self.assertEqual(tx.pending_path().read_bytes(), journal)
                    self.assertEqual({p: ops.snapshot(p) for p in original}, original)
                    self.assertIn("Resultado: rolled_back", self.recover("rollback"))
                    self.assertEqual(ops.snapshot(backup), backup_before)
                    self.assertEqual({p: ops.snapshot(p) for p in original}, original)
                    self.assertEqual(self.current_resources, [{"url": card["resource_url"], "type": "module"}])
            effect.assert_not_called()

    def test_DEF141_02_external_conflict_disables_rollback(self):
        card, path = self.resource_card()
        self.current_resources[:] = [{"url": card["resource_url"], "type": "module"}]
        record = self.prepare_card_recovery("remove")
        original = path.read_bytes()
        review = tx.recovery_review()
        self.assertEqual(review["opciones"], ["rollback"])
        journal = tx.pending_path().read_bytes()
        path.write_bytes(b"external change")
        self.assertEqual(tx.recovery_review()["opciones"], [])
        with self.assertRaisesRegex(ValueError, "vuelve a revisar"):
            tx.recover(review, "rollback")
        self.assertEqual(path.read_bytes(), b"external change")
        self.assertEqual(tx.pending_path().read_bytes(), journal)
        path.write_bytes(original)
        self.assertTrue(tx.backup_valid(record))
        self.recover("rollback")

    def test_DEF141_02_invalid_plan_with_resource_change_started_blocks_all(self):
        card, path = self.resource_card()
        self.current_resources[:] = [{"url": card["resource_url"], "type": "module"}]
        record = self.prepare_card_recovery("remove")
        record["resource_started"] = True
        tx.write(record, "fixture de expediente incompatible")
        journal = tx.pending_path().read_bytes()
        review = tx.recovery_review()
        self.assertEqual(review["opciones"], [])
        self.assertEqual(review["error planificación recursos"], "Recurso sin identificador")
        self.assertIn("No hay una alternativa segura disponible", web.recovery_screen(review))
        self.assertEqual(tx.pending_path().read_bytes(), journal)
        self.assertTrue(path.is_file())

    def test_DEF141_02_ambiguous_unavailable_and_foreign_card_removal(self):
        card, _ = self.resource_card()
        other_resources = [{"id": i, "url": card["resource_url"], "type": "module"} for i in ("a", "b")]
        for source, resource_review in (("ui_manager", {"recursos encontrados": other_resources}),
                                        ("ui_manager", {"estado": "Recursos no comprobados"}),
                                        ("hacs", {"recursos encontrados": other_resources})):
            with self.subTest(source=source, resource_review=resource_review):
                _, path = self.resource_card(source)
                with patch.object(ops, "resource_review", return_value=resource_review), \
                        patch.object(resources, "current") as query, patch.object(resources, "change_verified") as effect:
                    self.prepare_card_recovery("remove", source)
                    review = tx.recovery_review()
                    self.assertIsNone(review["error planificación recursos"])
                    self.assertEqual(review["opciones"], ["rollback", "complete"])
                    self.recover("complete")
                    self.assertFalse(path.exists())
                    query.assert_not_called()
                    effect.assert_not_called()

    def test_DEF141_02_required_ambiguous_or_unavailable_plan_blocks_update(self):
        card, path = self.resource_card()
        items = ops.catalog()
        # The installation already matches; still requires resource planning.
        next(i for i in items if i["id"] == card["id"])["sha256"] = ops.calculate_file_sha256(path)
        for raw in ({"recursos encontrados": [{"id": i, "url": card["resource_url"], "type": "module"} for i in ("a", "b")]},
                    {"estado": "Recursos no comprobados"}):
            with self.subTest(raw=raw), patch.object(ops, "catalog", return_value=items), \
                    patch.object(ops, "resource_review", return_value=raw):
                self.prepare_card_recovery("install")
                review = tx.recovery_review()
                self.assertEqual(review["opciones"], ["rollback"])
                self.assertIn("recurso único", review["error planificación recursos"])
                self.recover("rollback")

    def test_DEF141_02_valid_resource_and_integration_offer_both_choices(self):
        card, path = self.resource_card()
        marketplace = ops.known_paths(card)["hacs"]
        marketplace.parent.mkdir(parents=True)
        marketplace.write_bytes(b"marketplace card")
        self.current_resources[:] = [{"id": "stored", "url": card["resource_url"], "type": "module"}]
        self.prepare_card_recovery("remove")
        self.assertEqual(tx.recovery_review()["opciones"], ["rollback", "complete"])
        self.recover("rollback")
        self.assertEqual(self.current_resources[0]["id"], "stored")
        self.prepare_card_recovery("remove")
        self.assertEqual(tx.recovery_review()["opciones"], ["rollback", "complete"])
        self.recover("complete")
        self.assertFalse(path.exists())
        self.assertEqual(self.current_resources, [])
        self.assertEqual(marketplace.read_bytes(), b"marketplace card")
        with patch.object(resources, "current") as query, patch.object(resources, "change_verified") as effect:
            self.perform_remove_cut()
            self.assertEqual(tx.recovery_review()["opciones"], ["rollback", "complete"])
            self.recover("rollback")
            query.assert_not_called()
            effect.assert_not_called()

    def test_DEF141_02_core_unavailable_after_valid_review(self):
        card, path = self.resource_card()
        self.current_resources[:] = [{"id": "stored", "url": card["resource_url"], "type": "module"}]
        record = self.prepare_card_recovery("remove")
        with patch.object(resources, "current", side_effect=RuntimeError("Core offline")):
            review = tx.recovery_review()
            self.assertTrue(review["recursos no disponibles"])
            self.assertIsNone(review["error planificación recursos"])
            self.assertEqual(review["opciones"], ["rollback"])
            self.assertIn("Core no respondió", web.recovery_screen(review))
            record["resource_started"] = True
            tx.write(record, "fixture de recurso iniciado")
            self.assertEqual(tx.recovery_review()["opciones"], [])
        self.assertTrue(path.is_file())
        self.recover("rollback")

    def test_C13_exclusive_lock(self):
        with tx.locked():
            with self.assertRaises(OSError):
                with tx.locked():
                    self.fail("second lock accepted")


def crash_after_rename(root):
    with patch.object(ops, "ROOT", root), patch.object(preferences, "effective", return_value=dict(preferences.DEFAULTS)):
        item = ops.component("smart_entity_timer")
        active = ops.known_paths(item)["compartida"]
        real = fs.rename_exclusive
        def killed(a, b):
            real(a, b)
            if a == active:
                if os.name == "posix":
                    os.kill(os.getpid(), signal.SIGKILL)
                os._exit(75)
        with patch.object(fs, "rename_exclusive", side_effect=killed):
            ops.execute(ops.review("remove", item["id"], "compartida"))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--crash":
        crash_after_rename(Path(sys.argv[2]))
    else:
        unittest.main()
