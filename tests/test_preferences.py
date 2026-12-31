import json
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui_manager"))
import preferences as prefs


def historical(version, minimum=200, limit=5):
    result = {key: True for key in prefs.LEGACY - prefs.LEGACY_STRINGS}
    result.update({key: "" for key in prefs.LEGACY_STRINGS})
    result.update(local_inventory_component="manual", local_inventory_source="automatico",
                  local_inventory_type="frontend", restore_backup="latest_good",
                  minimum_free_space_mb=minimum, max_integration_backups=limit)
    if version == "1.2.0":
        del result["local_inventory_component"]
        del result["local_inventory_source"]
    return result


class Supervisor:
    """Models the options response and replacement contract verified in the audit."""
    def __init__(self, raw):
        self.raw = dict(raw)
        self.writes = []
        self.fault = None
        self.reads = 0

    def __call__(self, route, options=None):
        if route == "info":
            self.reads += 1
            if self.fault == "read":
                raise prefs.PreferenceError("API inaccesible")
            if self.fault == "concurrent" and self.reads == 3:
                self.raw["minimum_free_space_mb"] = 600
            return {"slug": "local_ui_manager", "options": dict(self.raw)}
        if route == "options/config":
            return {key: self.raw.get(key, default) for key, default in prefs.DEFAULTS.items()}
        if route == "options":
            self.writes.append(dict(options))
            if self.fault == "before_write":
                raise prefs.PreferenceError("Respuesta perdida")
            if self.fault == "race_no_cas":
                # A concurrent administrator wins just before the unconditional setter.
                self.raw["minimum_free_space_mb"] = 700
            self.raw = dict(options)
            if self.fault == "after_write":
                raise prefs.PreferenceError("Respuesta perdida")
            if self.fault == "different":
                self.raw["max_integration_backups"] = 19
            return {}
        raise AssertionError(route)


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "options.json"

    def attempt(self, supervisor, file_values=None):
        if file_values is None:
            file_values = {key: supervisor.raw.get(key, default) for key, default in prefs.DEFAULTS.items()}
        self.file.write_text(json.dumps(file_values))
        with patch.object(prefs, "request", side_effect=supervisor):
            return prefs.migrate(self.file)

    def test_M01_M08_M09_clean_already_migrated_no_write(self):
        for raw in ({}, prefs.DEFAULTS, {"minimum_free_space_mb": 450, "max_integration_backups": 12}):
            with self.subTest(raw=raw):
                supervisor = Supervisor(raw)
                for _ in range(3):
                    self.assertEqual(self.attempt(supervisor)[0], "innecesaria")
                self.assertEqual(supervisor.writes, [])

    def test_M02_to_M07_historical_defaults_and_personalized(self):
        for version, minimum, limit in [("1.2.0", 200, 5), ("1.2.0", 350, 8),
                                        ("1.3.0", 200, 5), ("1.3.0", 450, 12)]:
            with self.subTest(version=version, minimum=minimum):
                original = historical(version, minimum, limit)
                self.assertEqual(len(original), 17 if version == "1.2.0" else 19)
                supervisor = Supervisor(original)
                expected = {"minimum_free_space_mb": minimum, "max_integration_backups": limit}
                self.assertEqual(self.attempt(supervisor)[0], "completada")
                self.assertEqual(supervisor.raw, expected)
                self.assertEqual(supervisor.writes, [expected])
                self.assertEqual(self.attempt(supervisor)[0], "innecesaria")
                self.assertEqual(len(supervisor.writes), 1)

    def test_M10_ranges_and_missing(self):
        for minimum, limit in ((50, 1), (5000, 20)):
            supervisor = Supervisor(historical("1.3.0", minimum, limit))
            self.assertEqual(self.attempt(supervisor)[0], "completada")
        raw = historical("1.3.0", 450, 12)
        del raw["max_integration_backups"]
        supervisor = Supervisor(raw)
        self.assertEqual(self.attempt(supervisor)[0], "completada")
        self.assertEqual(supervisor.raw, {"minimum_free_space_mb": 450, "max_integration_backups": 5})

    def test_M11_M12_invalid_or_unexpected_preserved(self):
        cases = [("minimum_free_space_mb", value) for value in (True, 200.5, "200", 49, 5001, "!secret limit")]
        cases += [("max_integration_backups", 21), ("unrecognized", True), ("mushroom", "true"),
                  ("restore_backup", "!secret backup"), ("local_inventory_type", "invalid")]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                original = historical("1.3.0")
                original[key] = value
                supervisor = Supervisor(original)
                self.assertEqual(self.attempt(supervisor)[0], "pendiente")
                self.assertEqual(supervisor.raw, original)
                self.assertEqual(supervisor.writes, [])
        supervisor = Supervisor(historical("1.3.0"))
        supervisor.fault = "read"
        self.assertEqual(self.attempt(supervisor)[0], "pendiente")
        self.assertFalse(supervisor.writes)

    def test_M13_M15_write_uncertainty_and_restart(self):
        for fault, status in [("before_write", "pendiente"), ("after_write", "completada"), ("different", "pendiente")]:
            supervisor = Supervisor(historical("1.3.0", 450, 12))
            supervisor.fault = fault
            self.assertEqual(self.attempt(supervisor)[0], status)
            self.assertEqual(len(supervisor.writes), 1)
            if fault != "before_write":
                supervisor.fault = None
                self.assertEqual(self.attempt(supervisor)[0], "innecesaria")
                self.assertEqual(len(supervisor.writes), 1)

    def test_M14_read_discrepancy_and_concurrent_preferences(self):
        supervisor = Supervisor(historical("1.3.0", 450, 12))
        self.assertEqual(self.attempt(supervisor, prefs.DEFAULTS)[0], "pendiente")
        self.assertFalse(supervisor.writes)
        supervisor.reads = 0
        supervisor.fault = "concurrent"
        self.assertEqual(self.attempt(supervisor)[0], "pendiente")
        self.assertEqual(supervisor.raw["minimum_free_space_mb"], 600)
        self.assertFalse(supervisor.writes)

    def test_M14_documents_residual_non_atomic_api_interval(self):
        supervisor = Supervisor(historical("1.3.0", 450, 12))
        supervisor.fault = "race_no_cas"
        self.assertEqual(self.attempt(supervisor)[0], "completada")
        # The simulated documented contract has no CAS: the 700 update between
        # GET and POST is not observable by the later GET. Do not claim atomicity.
        self.assertEqual(supervisor.raw["minimum_free_space_mb"], 450)
        self.assertEqual(len(supervisor.writes), 1)

    def test_M16_no_filesystem_or_backup_changes(self):
        backup_dir = self.file.parent / "backups"
        backup_dir.mkdir()
        files = {backup_dir / str(i): str(i).encode() for i in range(8)}
        for path, data in files.items():
            path.write_bytes(data)
        supervisor = Supervisor(historical("1.2.0", 350, 2))
        self.assertEqual(self.attempt(supervisor)[0], "completada")
        self.assertEqual({path: path.read_bytes() for path in backup_dir.iterdir()}, files)

    def test_M18_api_write_only_own_options_and_token(self):
        response = BytesIO(b'{"result":"ok","data":{}}')
        with patch.dict("os.environ", {"SUPERVISOR_TOKEN": "fixture-token"}), \
                patch.object(prefs, "urlopen", return_value=response) as http:
            self.assertEqual(prefs.request("options", prefs.DEFAULTS), {})
        req = http.call_args.args[0]
        self.assertEqual(req.full_url, "http://supervisor/addons/self/options")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(json.loads(req.data), {"options": prefs.DEFAULTS})
        self.assertEqual(req.get_header("Authorization"), "Bearer fixture-token")


if __name__ == "__main__":
    unittest.main()
