import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ui_manager_alpha'))
import local_inventory as inv


class InventoryTests(unittest.TestCase):
    def test_all_six_catalog_items_are_selectable(self):
        catalog = json.loads((ROOT / 'ui_manager_alpha/components.json').read_text())
        self.assertEqual(len(catalog['components']), 6)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with patch.object(inv, 'CONFIG_ROOT', base), patch.object(inv, 'CATALOG_FILE', ROOT / 'ui_manager_alpha/components.json'):
                for item in catalog['components']:
                    if item['type'] == 'integration':
                        target = base / 'custom_components' / item['integration_id']
                        target.mkdir(parents=True)
                    else:
                        target = base / item['install_dir'].removeprefix('/config/') / item['filename']
                        target.parent.mkdir(parents=True)
                        target.write_text('test')
                    selected, info = inv.selected_component({'local_inventory_component': item['id']})
                    self.assertEqual(selected['name'], item['name'])
                    self.assertEqual(info['approved_version'], item['version'])

    def test_unknown_card_version_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / 'card.js'
            card.write_bytes(b'test')
            before = card.read_bytes()
            result = inv.inventory_frontend(card, 'Card', '')
            self.assertEqual(result['version_detected'], 'desconocida')
            self.assertEqual(card.read_bytes(), before)

    def test_outside_config_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = base / 'config'
            config.mkdir()
            outside = base / 'other'
            outside.write_text('x')
            with patch.object(inv, 'CONFIG_ROOT', config):
                with self.assertRaises(inv.InventoryError):
                    inv.resolve_config_path(str(outside))

    def test_ambiguous_copies_require_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            hacs = base / 'www/community/mini-graph-card/mini-graph-card-bundle.js'
            managed = base / 'www/ui-components/mini-graph-card/mini-graph-card-bundle.js'
            for card in (hacs, managed):
                card.parent.mkdir(parents=True)
                card.write_text('x')
            with patch.object(inv, 'CONFIG_ROOT', base), patch.object(inv, 'CATALOG_FILE', ROOT / 'ui_manager_alpha/components.json'):
                with self.assertRaises(inv.InventoryError):
                    inv.selected_component({'local_inventory_component': 'mini_graph_card'})
                selected, _ = inv.selected_component({'local_inventory_component': 'mini_graph_card', 'local_inventory_source': 'hacs'})
                self.assertEqual(selected['path'], str(hacs))

    def test_parent_traversal_rejected(self):
        with self.assertRaises(inv.InventoryError):
            inv.resolve_config_path('/config/a/../b')


if __name__ == '__main__':
    unittest.main()
