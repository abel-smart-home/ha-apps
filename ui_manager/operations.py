"""Controlled operations. All paths are derived from the catalog."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import backup_manager as backups
import local_inventory as inventory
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


def safe_path(path):
    """Reject all links, special files, traversal and paths outside the config mount."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError(f"Ruta no autorizada: {path}")
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise ValueError(f"Enlace simbólico no permitido: {parent}")
        if parent.exists() and parent != path and not parent.is_dir():
            raise ValueError(f"Ruta padre inválida: {parent}")
    if path.exists() and not (path.is_file() or path.is_dir()):
        raise ValueError(f"Tipo de archivo no permitido: {path}")
    return path


def snapshot(path):
    """Hash every file, including cache files; never follow links."""
    safe_path(path)
    if not path.exists():
        return None
    entries = [path] if path.is_file() else [path, *sorted(path.rglob("*"))]
    manifest = []
    for entry in entries:
        safe_path(entry)
        mode = entry.lstat().st_mode
        name = entry.relative_to(path).as_posix()
        if stat.S_ISDIR(mode):
            manifest.append((name, "dir", 0, ""))
        elif stat.S_ISREG(mode):
            if entry.stat().st_nlink != 1:
                raise ValueError(f"Enlace duro no permitido: {entry}")
            digest = calculate_file_sha256(entry)
            if not digest:
                raise ValueError(f"No se pudo leer {entry}")
            manifest.append((name, "file", entry.stat().st_size, digest))
        else:
            raise ValueError(f"Archivo especial: {entry}")
    return manifest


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
    if not path.is_dir() or snapshot(path) is None:
        raise ValueError("Respaldo no disponible")
    meta = safe_path(path.with_suffix(".json"))
    if meta.exists():
        snapshot(meta)
        backups.read_json(meta)  # malformed metadata is not a legacy backup
    manifest = backups.read_json(path / "manifest.json")
    if manifest.get("domain") != item["integration_id"]:
        raise ValueError("El dominio del respaldo no corresponde")
    return backups.validate_backup(path, backups.load_integration_definition(CATALOG, item["id"]))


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


def remove_resource(item, planned):
    """Only remove an unambiguous UI Manager resource using Core's WebSocket API."""
    matches = planned.get("recursos encontrados", [])
    if len(matches) != 1 or not matches[0].get("id"):
        return "Recursos conservados: no hay un recurso único verificable."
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
            current = resources.matching_resources(resources.list_resources(conn, 1), item["resource_url"])
            if current != matches:
                raise ValueError("Los recursos cambiaron desde la revisión")
            conn.send(json.dumps({"id": 2, "type": "lovelace/resources/delete", "resource_id": matches[0]["id"]}))
            if not resources.wait_for_response(conn, 2).get("success"):
                raise ValueError("Core no aceptó la eliminación")
            if resources.matching_resources(resources.list_resources(conn, 3), item["resource_url"]):
                raise ValueError("No se pudo verificar la eliminación")
            return f"Recurso retirado mediante Core: {matches[0]['url']}"
        finally:
            conn.close()
    except Exception as error:
        return f"No se pudo confirmar el retiro del recurso: {error}. Compruébalo en la interfaz de Core."


def review(action, key, source, backup=""):
    item = component(key)
    path = safe_path(known_paths(item)[source])
    observed = snapshot(path)
    if observed is not None:
        inspect(item, source)
    plan = {"acción": action, "id": key, "nombre": item["name"], "copia": source,
            "ruta": str(path), "estado": fingerprint(observed), "archivos actuales": observed,
            "catálogo": fingerprint(item)}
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
        if item["type"] == "integration":
            plan["efectos"] += " La carpeta puede ser compartida con HACS. Reinicia Core si cambia."
    else:
        raise ValueError("Acción desconocida")
    return plan


def copy_verified(source, target, expected):
    safe_path(source)
    safe_path(target)
    if target.exists():
        raise ValueError(f"Destino ya existe: {target}")
    check_space(target, expected)
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.copy2(source, target, follow_symlinks=False)
    if snapshot(target) != expected or snapshot(source) != expected:
        raise ValueError(f"No se pudo verificar la copia: {target}")


def integration_backup(item, path, expected, reason):
    root = backup_root(item)
    root.mkdir(parents=True, exist_ok=True)
    target = root / backups.next_backup_name(root)
    manifest = backups.read_json(path / "manifest.json")
    if manifest.get("domain") != item["integration_id"] or not manifest.get("version"):
        raise ValueError("Manifest sin dominio o versión válida; no se retirarán archivos")
    staging = root / (".ui-manager-backup-" + uuid.uuid4().hex)
    copy_verified(path, staging, expected)
    checksum = calculate_tree_sha256(staging)
    metadata = {"schema_version": 2, "created_at": datetime.now(timezone.utc).isoformat(),
                "component_id": item["id"], "component_name": item["name"],
                "integration_id": item["integration_id"], "reason": reason,
                "health": "GOOD" if checksum == item["sha256"] else "UNKNOWN",
                "version": manifest["version"], "sha256": checksum, "expected_sha256": item["sha256"]}
    # Publish metadata first. An interrupted copy is never a selectable legacy backup.
    safe_path(target.with_suffix(".json")).write_text(json.dumps(metadata), encoding="utf-8")
    staging.rename(target)
    validated_backup(item, target.name)
    return target


def remove(plan, item, path):
    expected = plan["archivos actuales"]
    if item["type"] == "integration":
        backup = integration_backup(item, path, expected, "pre_uninstall")
    else:
        root = safe_path(ROOT / "ui-manager/card-backups" / item["id"] / uuid.uuid4().hex)
        root.mkdir(parents=True)
        backup = root / path.name
        copy_verified(path, backup, expected)
        safe_path(root / "resource-review.json").write_text(json.dumps(plan["recursos"], ensure_ascii=False), encoding="utf-8")
    if snapshot(path) != expected:
        raise ValueError(f"La copia cambió; respaldo conservado en {backup}")
    # Rename first. The original remains recoverable in the verified backup.
    quarantine = safe_path(path.with_name(path.name + ".ui-manager-removed-" + uuid.uuid4().hex))
    path.rename(quarantine)
    try:
        if quarantine.is_dir():
            shutil.rmtree(quarantine)
        else:
            quarantine.unlink()
    except OSError as error:
        return f"Copia retirada de {path}; limpieza incompleta en {quarantine}: {error}. Respaldo: {backup}. {plan['efectos y pasos pendientes']}"
    resource_result = ""
    if item["type"] == "frontend" and plan["copia"] == "ui_manager":
        resource_result = remove_resource(item, plan["recursos"])
    return (f"Retirado: {path}\nRespaldo verificado: {backup}\n{resource_result}\n"
            f"Revisión de recursos: {json.dumps(plan['recursos'], ensure_ascii=False)}\n"
            f"Referencias: {json.dumps(plan['referencias'], ensure_ascii=False)}\n"
            f"{plan['efectos y pasos pendientes']}\n{plan['mantenimiento']}.")


def restore(plan, item, path):
    info = validated_backup(item, plan["respaldo"])
    expected = plan["archivos del respaldo"]
    current = plan["archivos actuales"]
    path.parent.mkdir(parents=True, exist_ok=True)
    safety = integration_backup(item, path, current, "pre_restore") if current is not None else None
    staging = safe_path(path.with_name(path.name + ".ui-manager-stage-" + uuid.uuid4().hex))
    old = safe_path(path.with_name(path.name + ".ui-manager-previous-" + uuid.uuid4().hex))
    copy_verified(info.path, staging, expected)
    if snapshot(path) != current:
        raise ValueError(f"Destino cambió; staging conservado en {staging}")
    if current is not None:
        path.rename(old)
    try:
        staging.rename(path)
    except OSError:
        if old.exists() and not path.exists():
            old.rename(path)
        raise
    if snapshot(path) != expected:
        raise ValueError(f"Error de verificación final; respaldo previo {safety}, anterior {old}")
    if old.exists():
        try:
            shutil.rmtree(old)
        except OSError:
            return f"Restaurado {path}; copia anterior aún en {old}. Respaldo {safety}. Reinicia Core."
    return f"Restaurado {path} · versión {info.version}. Respaldo previo: {safety or 'no había copia'}. Reinicia Core. Solo archivos."


def safety_for_manager(item):
    # Existing manager can prune backups and write shared reports. Reject links
    # before invoking it, including stale staging directories.
    for name in ("reports", "diagnostics", "state", "backups"):
        directory = safe_path(ROOT / "ui-manager" / name)
        if directory.exists():
            for entry in directory.rglob("*"):
                safe_path(entry)
                if entry.is_file() and entry.stat().st_nlink != 1:
                    raise ValueError(f"Enlace duro: {entry}")
    path = known_paths(item)["compartida" if item["type"] == "integration" else "ui_manager"]
    for base in (ROOT / "www", ROOT / "custom_components", ROOT / "ui-manager"):
        safe_path(base)
    if item["type"] == "frontend":
        snapshot(path.parent)
    else:
        for suffix in (".ui_manager_new", ".ui_manager_previous"):
            stale = safe_path(path.with_name(path.name + suffix))
            if stale.exists():
                raise ValueError(f"Carpeta temporal previa: {stale}. Revísala manualmente.")
        check_space(path.parent, snapshot(path))


def run_script(name, args, options):
    with tempfile.TemporaryDirectory() as tmp:
        options_path = Path(tmp) / "options.json"
        options_path.write_text(json.dumps(options), encoding="utf-8")
        env = dict(os.environ, UI_MANAGER_OPTIONS_FILE=str(options_path), UI_MANAGER_CONFIG_ROOT=str(ROOT))
        result = subprocess.run([sys.executable, str(CATALOG.parent / name), *map(str, args)],
                                env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        return result.returncode, result.stdout + result.stderr


def install(item):
    safety_for_manager(item)
    options = {c["option"]: c["id"] == item["id"] for c in catalog()}
    # Retain numeric preferences from 1.3.0, never its persistent action flags.
    previous = backups.read_options(OPTIONS)
    try:
        minimum_space = int(previous.get("minimum_free_space_mb", 200))
    except (TypeError, ValueError):
        minimum_space = 200
    options.update({"minimum_free_space_mb": max(50, min(5000, minimum_space)),
                    "max_integration_backups": backups.configured_backup_limit(previous)})
    code, result = run_script("preflight.py", [CATALOG, "--mode", "MANTENIMIENTO"], options)
    if code:
        return "Diagnóstico bloqueó la instalación.\n" + result
    with tempfile.TemporaryDirectory() as tmp:
        results, state = Path(tmp) / "results.tsv", Path(tmp) / "state.json"
        code, output = run_script("component_manager.py", [CATALOG, results, state], options)
        if state.exists() and results.exists():
            data = json.loads(state.read_text())
            _, details = run_script("create_report.py", [str(data.get("integration_changed", False)).lower(), results, CATALOG, state], options)
            output += details
        return f"Resultado mantenimiento (código {code}).\n{result}\n{output}\nReinicia Core si cambió una integración."


def execute(plan):
    current = review(plan["acción"], plan["id"], plan["copia"], plan.get("respaldo", ""))
    if current != plan:
        raise ValueError("El estado cambió desde la revisión. Vuelve a revisar.")
    item = component(plan["id"])
    path = known_paths(item)[plan["copia"]]
    action = plan["acción"]
    reports = safe_path(ROOT / "ui-manager/operation-reports")
    reports.mkdir(parents=True, exist_ok=True)
    check_space(reports, None, 1024 * 1024)
    try:
        if action == "remove":
            message = remove(plan, item, path)
        elif action == "restore":
            message = restore(plan, item, path)
        else:
            message = install(item)
    except Exception as error:
        message = f"Operación incompleta: {error}\nDestino: {path}\nExiste en este momento: {path.exists()}\nRevisa respaldos y carpetas temporales antes de repetir."
        try:
            report(message)
        except OSError:
            pass
        raise
    return report(message)


def inventory_report(key, source):
    item = component(key)
    details = inspect(item, source)
    if not details["instalado"]:
        raise ValueError("Copia no encontrada")
    path = known_paths(item)[source]
    result = inventory.inventory_frontend(path, item["name"], "") if item["type"] == "frontend" else inventory.inventory_integration(path, item["name"], "")
    return report("INVENTARIO SOLO LECTURA\n" + json.dumps(details | result, ensure_ascii=False, indent=2) +
                  "\nLa comparación es del archivo JS o árbol de integración y no demuestra origen oficial. No se aprueba el catálogo.")
