"""Controlled operations. All paths are derived from the catalog."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import backup_manager as backups
import local_inventory as inventory
import preferences
import durable
import transaction
from checksum_utils import calculate_file_sha256, calculate_tree_sha256

ROOT = Path(os.environ.get("UI_MANAGER_CONFIG_ROOT", "/config"))
CATALOG = Path(__file__).with_name("components.json")
OPTIONS = Path("/data/options.json")
UNKNOWN = "desconocida"


def catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))["components"]


def component(key):
    return next(item for item in catalog() if item["id"] == key)


def known_paths(item):
    if item["type"] == "integration":
        return {"compartida": ROOT / "custom_components" / item["integration_id"]}
    return {
        "ui_manager": ROOT / item["install_dir"].removeprefix("/config/") / item["filename"],
        "hacs": ROOT / "www/community" / inventory.HACS_FRONTEND_DIRS[item["id"]] / item["filename"],
    }


def linux_mountpoints():
    if not durable.LINUX:
        return set()
    try:
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        return {Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), line.split()[4]))
                for line in lines}
    except (OSError, IndexError, ValueError) as error:
        raise ValueError("No se pudieron verificar los puntos de montaje") from error


def safe_path(path):
    """Reject all links, special files, traversal and paths outside the config mount."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError(f"Ruta no autorizada: {path}")
    mounts = linux_mountpoints()
    if any(mount.is_relative_to(path) for mount in mounts):
        raise ValueError(f"Montaje anidado no autorizado: {path}")
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise ValueError(f"Enlace simbólico no permitido: {parent}")
        if parent != ROOT and parent.is_relative_to(ROOT) and parent in mounts:
            raise ValueError(f"Montaje anidado no autorizado: {parent}")
        if parent.exists() and parent != path and not parent.is_dir():
            raise ValueError(f"Ruta padre inválida: {parent}")
    if path.exists() and not (path.is_file() or path.is_dir()):
        raise ValueError(f"Tipo de archivo no permitido: {path}")
    return path


def snapshot(path):
    """Hash every file, including cache files; never follow links."""
    return durable.snapshot(safe_path(path))


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def check_space(path, manifest, minimum=0):
    safe_path(path)
    while not path.exists():
        path = path.parent
    needed = sum(entry[2] for entry in (manifest or []))
    if shutil.disk_usage(path).free < needed + minimum:
        raise ValueError("Espacio libre insuficiente para el respaldo o la restauración")


def read_version(item, path):
    if item["type"] == "integration" and path.is_dir():
        return backups.read_manifest_version(path / "manifest.json") or UNKNOWN
    return UNKNOWN


def inspect(item, source):
    path = safe_path(known_paths(item)[source])
    snap = snapshot(path)
    installed = path.is_dir() if item["type"] == "integration" else path.is_file()
    if snap is not None and not installed:
        raise ValueError(f"Tipo de ruta inesperado: {path}")
    checksum = (calculate_tree_sha256(path) if item["type"] == "integration"
                else calculate_file_sha256(path)) if installed else ""
    return {
        "ruta": str(path), "instalado": installed, "versión detectada": read_version(item, path),
        "versión aprobada": item["version"], "SHA-256 local": checksum or "desconocida",
        "comparación": ("coincide" if checksum == item["sha256"] else "diferente") if checksum else "no disponible",
        "origen": {"compartida": "Carpeta compartida HACS/UI Manager; origen no probado",
                   "hacs": "Ruta habitual HACS; origen no probado",
                   "ui_manager": "Ruta UI Manager; origen no probado"}[source],
        "repositorio": "/".join(item["url"].split("/")[:5]),
    }


def backup_root(item):
    return safe_path(ROOT / "ui-manager/backups" / item["integration_id"])


def available_backups(item):
    definition = backups.load_integration_definition(CATALOG, item["id"])
    root = backup_root(item)
    for path in backups.list_backup_directories(root):
        try:
            info = validated_backup(item, path.name)
            yield path.name, (f"{path.name} · {info.version} · {info.health} · "
                              f"fecha {info.created_at or 'desconocida'} · origen desconocido · {path}")
        except (ValueError, OSError, backups.BackupError):
            continue


def validated_backup(item, name):
    if not backups.BACKUP_NAME_PATTERN.fullmatch(name):
        raise ValueError("Nombre de respaldo inválido")
    path = backup_root(item) / name
    original = snapshot(path)
    if not path.is_dir() or original is None:
        raise ValueError("Respaldo no disponible")
    meta = safe_path(path.with_suffix(".json"))
    original_meta = snapshot(meta)
    if meta.exists():
        metadata = backups.read_json(meta)  # malformed metadata is not a legacy backup
        if "full_snapshot_sha256" in metadata and metadata["full_snapshot_sha256"] != fingerprint(original):
            raise ValueError("La huella completa del respaldo no coincide")
    manifest = backups.read_json(path / "manifest.json")
    if manifest.get("domain") != item["integration_id"]:
        raise ValueError("El dominio del respaldo no corresponde")
    info = backups.validate_backup(path, backups.load_integration_definition(CATALOG, item["id"]))
    if snapshot(path) != original or snapshot(meta) != original_meta:
        raise ValueError("El respaldo cambió durante la validación")
    return info


def report(message):
    root = safe_path(ROOT / "ui-manager/operation-reports")
    root.mkdir(parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    path = safe_path(root / (name + ".txt"))
    path.write_text(message + "\n", encoding="utf-8")
    return f"{message}\nReporte: {path}"


def resource_review(item, source):
    if item["type"] != "frontend":
        return {"estado": "No se comprobaron entradas, entidades, paneles ni automatizaciones"}
    try:
        import register_resource as resources
        import websocket
        conn = websocket.create_connection(resources.WEBSOCKET_URL, timeout=5, suppress_origin=True)
        try:
            if resources.receive_json(conn).get("type") != "auth_required":
                raise ValueError("Autenticación no disponible")
            conn.send(json.dumps({"type": "auth", "access_token": os.environ["SUPERVISOR_TOKEN"]}))
            if resources.receive_json(conn).get("type") != "auth_ok":
                raise ValueError("Autenticación rechazada")
            listed = resources.list_resources(conn, 1)
        finally:
            conn.close()
        urls = [item["resource_url"]] if source == "ui_manager" else [
            f"/hacsfiles/{inventory.HACS_FRONTEND_DIRS[item['id']]}/{item['filename']}",
            f"/local/community/{inventory.HACS_FRONTEND_DIRS[item['id']]}/{item['filename']}"]
        matches = [r for r in listed if str(r.get("url", "")).split("?")[0] in urls]
        return {"recursos encontrados": matches, "estado": "Solo recursos Lovelace de almacenamiento consultados; YAML y referencias no comprobados"}
    except Exception:
        return {"estado": "Recursos no comprobados; revisar manualmente en Home Assistant"}


def reference_review(item):
    """Informative only: search a few known configuration files, never edit them."""
    needles = [item.get("integration_id", ""), item.get("filename", ""), item.get("resource_url", "")]
    needles = [needle.casefold() for needle in needles if needle]
    candidates = [ROOT / name for name in ("configuration.yaml", "automations.yaml", "scripts.yaml", "ui-lovelace.yaml")]
    storage = ROOT / ".storage"
    try:
        safe_path(storage)
        candidates.extend(storage.glob("lovelace*"))
    except ValueError:
        pass
    found, unverified = [], []
    for path in candidates:
        try:
            safe_path(path)
            if not path.exists():
                continue
            if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
                raise ValueError("No comprobable")
            content = path.read_text(encoding="utf-8").casefold()
            if any(needle in content for needle in needles):
                found.append(str(path))
        except (OSError, ValueError):
            unverified.append(str(path))
    return {"posibles referencias": sorted(found), "archivos no comprobados": sorted(unverified),
            "alcance": "Búsqueda textual limitada; includes, otras rutas y referencias indirectas o dinámicas no comprobadas."}


def review(action, key, source, backup=""):
    item = component(key)
    path = safe_path(known_paths(item)[source])
    observed = snapshot(path)
    detected = inspect(item, source) if observed is not None else None
    plan = {"acción": action, "id": key, "nombre": item["name"], "copia": source,
            "ruta": str(path), "estado": fingerprint(observed), "archivos actuales": observed,
            "catálogo": fingerprint(item), "preferencias": preferences.effective()}
    if action == "remove":
        if observed is None:
            raise ValueError("No existe la copia seleccionada")
        plan["recursos"] = resource_review(item, source)
        plan["referencias"] = reference_review(item)
        plan["efectos y pasos pendientes"] = (
            "Se retirarán solo los archivos enumerados, con respaldo previo. "
            "Revisa y elimina manualmente las entradas en Ajustes > Dispositivos y servicios "
            "y en HACS si corresponde. Pueden afectarse entidades, dispositivos, paneles y automatizaciones. Reinicia Core."
            if item["type"] == "integration" else
            "Se retirará el JS enumerado y, para UI Manager, el recurso identificado si es único y Core lo permite. "
            "Conserva los demás archivos, incluso el marcador de versión. "
            "Revisa recursos en Ajustes > Paneles > Recursos y en HACS. Pueden quedar tarjetas rotas. "
            "Recarga el navegador. Referencias YAML y paneles no comprobadas.")
        plan["mantenimiento"] = ("No hay selección persistente en UI Manager. Una instalación posterior requiere acción explícita. "
                                 "Si HACS administra la copia, revisa su configuración por separado.")
    elif action == "restore":
        if item["type"] != "integration":
            raise ValueError("Restauración automática limitada a integraciones")
        info = validated_backup(item, backup)
        plan.update({"respaldo": backup, "versión del respaldo": info.version, "clasificación": info.health,
                     "fecha": info.created_at or "desconocida", "origen": "desconocido",
                     "ruta del respaldo": str(info.path), "archivos del respaldo": snapshot(info.path),
                     "metadatos del respaldo": snapshot(info.path.with_suffix(".json")),
                     "efectos": "Se reemplaza el árbol completo. Se respalda el árbol actual. Reinicia Core. No restaura configuración, entidades ni credenciales."})
    elif action == "install":
        if source == "hacs":
            raise ValueError("El catálogo instala en la ruta UI Manager o compartida")
        plan["efectos"] = f"Instala/verifica {item['version']} desde {item['url']} con SHA-256 aprobado. Puede reemplazar una copia existente."
        plan["instalación actual coincide"] = bool(detected and detected["comparación"] == "coincide" and
                                                   (item["type"] == "frontend" or detected["versión detectada"] == item["version"]))
        if item["type"] == "frontend":
            plan["recursos"] = resource_review(item, source)
        if item["type"] == "integration":
            plan["efectos"] += " La carpeta puede ser compartida con HACS. Reinicia Core si cambia."
            if not plan["instalación actual coincide"]:
                plan["retención revisada"] = retention_candidates(item, plan["preferencias"], observed is not None)
    else:
        raise ValueError("Acción desconocida")
    marker = transaction.marker_path(item, plan)
    if marker:
        plan["marcador anterior"] = snapshot(marker)
        content = durable.read_file(marker, 4096) if plan["marcador anterior"] is not None else None
        if content is not None and (len(plan["marcador anterior"]) != 1 or plan["marcador anterior"][0][3] != hashlib.sha256(content).hexdigest()):
            raise ValueError("El marcador cambió durante la revisión")
        plan["contenido marcador"] = content.hex() if content is not None else None
    return plan


def retention_candidates(item, selected_preferences, new_backup):
    root = backup_root(item)
    candidates = []
    verified = []
    for path in backups.list_backup_directories(root):
        try:
            info = validated_backup(item, path.name)
            verified.append((path, info))
        except (ValueError, OSError, backups.BackupError):
            continue
    keep = set()
    newest_good = next((p.name for p, info in verified if info.health == "GOOD"), None)
    if newest_good:
        keep.add(newest_good)
    limit = selected_preferences["max_integration_backups"] - int(new_backup)
    for path, _ in verified:
        if len(keep) < limit:
            keep.add(path.name)
    for path, _ in verified:
        if path.name not in keep:
            candidates.append({"nombre": path.name, "archivos": snapshot(path), "metadatos": snapshot(path.with_suffix(".json"))})
    return candidates


def run_script(name, args, options):
    with tempfile.TemporaryDirectory() as tmp:
        options_path = Path(tmp) / "options.json"
        options_path.write_text(json.dumps(options), encoding="utf-8")
        env = dict(os.environ, UI_MANAGER_OPTIONS_FILE=str(options_path), UI_MANAGER_CONFIG_ROOT=str(ROOT))
        result = subprocess.run([sys.executable, str(CATALOG.parent / name), *map(str, args)],
                                env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        return result.returncode, result.stdout + result.stderr


def execute(plan):
    return transaction.execute(plan)


def inventory_report(key, source):
    item = component(key)
    details = inspect(item, source)
    if not details["instalado"]:
        raise ValueError("Copia no encontrada")
    path = known_paths(item)[source]
    result = inventory.inventory_frontend(path, item["name"], "") if item["type"] == "frontend" else inventory.inventory_integration(path, item["name"], "")
    return report("INVENTARIO SOLO LECTURA\n" + json.dumps(details | result, ensure_ascii=False, indent=2) +
                  "\nLa comparación es del archivo JS o árbol de integración y no demuestra origen oficial. No se aprueba el catálogo.")
