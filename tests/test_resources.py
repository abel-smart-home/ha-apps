import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui_manager"))
import register_resource as resources


class ResourceTests(unittest.TestCase):
    def test_C08_lost_response_create_update_delete(self):
        base = "/local/ui-components/mushroom/mushroom.js"
        old = [{"id": "old", "url": base + "?v=1", "type": "module"}]
        new = [{"id": "old", "url": base + "?v=2", "type": "module"}]
        no_id = [{**new[0], "id": ""}]
        for before, desired, actual, command in [
                ([], no_id, new, "create"), (old, new, new, "update"), (old, [], [], "delete")]:
            with self.subTest(command=command):
                connection = Mock()
                with patch.object(resources, "connect", return_value=connection), \
                        patch.object(resources, "list_resources", return_value=before), \
                        patch.object(resources, "wait_for_response", side_effect=OSError("response lost")), \
                        patch.object(resources, "current", return_value=actual) as query:
                    self.assertEqual(resources.change_verified(base, before, desired), actual)
                sent = json.loads(connection.send.call_args.args[0])
                self.assertEqual(sent["type"], "lovelace/resources/" + command)
                self.assertEqual(connection.send.call_count, 1)
                query.assert_called_once_with(base)

    def test_C09_changed_or_ambiguous_resource_preserved(self):
        base = "/local/ui-components/mushroom/mushroom.js"
        old = [{"id": "old", "url": base + "?v=1", "type": "module"}]
        for current in [[{**old[0], "id": "external"}], old + [{**old[0], "id": "external"}]]:
            connection = Mock()
            with patch.object(resources, "connect", return_value=connection), \
                    patch.object(resources, "list_resources", return_value=current):
                with self.assertRaisesRegex(ValueError, "Conflicto"):
                    resources.change_verified(base, old, [])
            connection.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
