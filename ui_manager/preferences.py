"""Read and migrate only the two non-action preferences through Supervisor."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


DEFAULTS = {"minimum_free_space_mb": 200, "max_integration_backups": 5}
LIMITS = {"minimum_free_space_mb": (50, 5000), "max_integration_backups": (1, 20)}
LEGACY = frozenset({
    "diagnostic_only_enabled", "local_inventory_enabled", "local_inventory_component",
    "local_inventory_source", "local_inventory_type", "local_inventory_name",
    "local_inventory_version", "local_inventory_path", "restore_backup_enabled",
    "restore_component", "restore_backup", "mini_graph_card", "mushroom",
    "modern_circular_gauge", "sonofflan", "spook", "smart_entity_timer",
})
LEGACY_STRINGS = frozenset({"local_inventory_component", "local_inventory_source",
                            "local_inventory_type", "local_inventory_name", "local_inventory_version",
                            "local_inventory_path", "restore_component", "restore_backup"})
LEGACY_CHOICES = {
    "local_inventory_component": {"manual", "mini_graph_card", "mushroom", "modern_circular_gauge",
                                  "sonofflan", "spook", "smart_entity_timer"},
    "local_inventory_source": {"automatico", "hacs", "ui_manager"},
    "local_inventory_type": {"frontend", "integration"},
}
OPTIONS_FILE = Path("/data/options.json")


class PreferenceError(ValueError):
    pass


def request(path, options=None):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise PreferenceError("No hay autorización para consultar Supervisor.")
    body = None if options is None else json.dumps({"options": options}).encode()
    req = Request(f"http://supervisor/addons/self/{path}", data=body,
                  headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=8) as response:
            result = json.load(response)
    except (OSError, ValueError):
        raise PreferenceError("No se pudo confirmar la respuesta de Supervisor.") from None
    if not isinstance(result, dict) or result.get("result") != "ok" or not isinstance(result.get("data"), dict):
        raise PreferenceError("Respuesta de configuración de Supervisor no reconocida.")
    return result["data"]


def raw_options():
    info = request("info")
    slug = info.get("slug")
    if not isinstance(slug, str) or not (slug in {"ui_manager", "ui_manager_alpha"}
            or slug.endswith(("_ui_manager", "_ui_manager_alpha"))):
        raise PreferenceError("No se pudo identificar la aplicación propia.")
    options = info.get("options")
    if not isinstance(options, dict):
        raise PreferenceError("Opciones persistidas no reconocidas.")
    return options


def validated(options):
    if not isinstance(options, dict) or set(options) - DEFAULTS.keys() - LEGACY:
        raise PreferenceError("Hay opciones inesperadas; revisa la configuración de UI Manager.")
    for key in LEGACY.intersection(options):
        value = options[key]
        if key in LEGACY_STRINGS:
            valid = isinstance(value, str) and not value.startswith("!secret ")
            if valid and key in LEGACY_CHOICES:
                valid = value in LEGACY_CHOICES[key]
        else:
            valid = type(value) is bool
        if not valid:
            raise PreferenceError(f"Opción histórica {key} no reconocida; se conservó para revisión.")
    result = {}
    for key, (low, high) in LIMITS.items():
        value = options.get(key, DEFAULTS[key])
        if type(value) is not int or not low <= value <= high:
            raise PreferenceError(f"Preferencia {key} no válida; conserva el valor y revísalo en Configuración.")
        result[key] = value
    return result


def effective():
    """Obtain current preferences, including changes saved since process start."""
    current = validated(raw_options())
    configured = request("options/config")
    if set(configured) != DEFAULTS.keys() or validated(configured) != current:
        raise PreferenceError("Las preferencias persistidas y efectivas difieren; vuelve a revisarlas.")
    return current


def migrate(options_file=None):
    """One guarded attempt; read back even if the write response was uncertain."""
    try:
        before = raw_options()
        desired = validated(before)
        if not LEGACY.intersection(before):
            return "innecesaria", "Preferencias reconocidas; no se escribió configuración."
        path = options_file if options_file is not None else OPTIONS_FILE
        try:
            file_options = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise PreferenceError("No se pudo verificar el fichero de opciones generado por Supervisor.") from None
        if not isinstance(file_options, dict) or set(file_options) != DEFAULTS.keys() or validated(file_options) != desired:
            raise PreferenceError("Las preferencias de arranque no coinciden con las persistidas; no se depuraron opciones.")
        if effective() != desired or raw_options() != before:
            raise PreferenceError("Las opciones cambiaron durante la revisión; no se depuraron.")
        try:
            request("options", desired)
        except PreferenceError:
            # The write could have committed before its response was lost.
            pass
        if raw_options() != desired or effective() != desired:
            raise PreferenceError("No se pudo confirmar la depuración; conserva y revisa la configuración actual.")
        return "completada", "Preferencias conservadas; claves históricas retiradas."
    except PreferenceError as error:
        return "pendiente", str(error)
