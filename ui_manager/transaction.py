"""A single durable, explicitly recoverable maintenance operation."""
from __future__ import annotations

import json
import hashlib
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import durable as fs


MAX_RECORD = 8 * 1024 * 1024
MAX_AUXILIARY_FILE = 256 * 1024
REPORT_FIXED_RESERVE = 16 * 1024
UUID = re.compile(r"[0-9a-f]{32}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")

# The alpha and catalog candidate used these entries. Their paths and resource
# types are identical to the current catalog. They are only used to recover
# a verified pending operation, and are never offered for a new install.
PREVIOUS_RELEASES = {
    "mini_graph_card": ("0.13.0", "4d8b986f3cd693c0f7771d2f5574008bc39c45ecb450aec067906150be2dfabd", None),
    "mushroom": ("5.4.0", "f8bf43b55625bdd9214c79436c337901349fe5cac247b53a87d183165b65c680", None),
    "modern_circular_gauge": ("0.14.1", "14c9165e1204d061ff5143283106b7daa5536c69c63e2047b876060c7ca8943e", None),
    "spook": ("5.0.0", "7da7fb098063940902afbacc1a206eb85a70e94339575e5eaf036b371c05b29a", "2026.3.0"),
}


def recorded_component(plan):
    item = ops().component(plan["id"])
    if plan["catálogo"] == ops().fingerprint(item):
        return item
    previous = PREVIOUS_RELEASES.get(item["id"])
    if previous is not None:
        version, digest, minimum = previous
        historical = dict(item, version=version, sha256=digest,
                          url=item["url"].replace(f"/v{item['version']}/", f"/v{version}/"))
        if minimum is None:
            historical.pop("min_home_assistant", None)
        else:
            historical["min_home_assistant"] = minimum
        if plan["catálogo"] == ops().fingerprint(historical):
            return historical
    raise ValueError("El catálogo del expediente no corresponde")


def valid_manifest(value):
    if value is None:
        return True
    if not isinstance(value, list) or not value:
        return False
    names = set()
    for entry in value:
        if not isinstance(entry, list) or len(entry) != 5:
            return False
        name, kind, size, digest, mode = entry
        if not isinstance(name, str) or name in names or not name or "\\" in name:
            return False
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts or (name != "." and relative.as_posix() != name):
            return False
        if type(size) is not int or size < 0 or type(mode) is not int or not 0 <= mode <= 0o7777:
            return False
        if kind == "dir":
            if size or digest != "":
                return False
        elif kind != "file" or not isinstance(digest, str) or not SHA.fullmatch(digest):
            return False
        names.add(name)
    return "." in names


def ops():
    import operations
    return operations


def directory():
    return ops().ROOT / "ui-manager/operations"


def pending_path():
    return directory() / "pending.json"


def snapshot(path):
    return fs.snapshot(ops().safe_path(path))


@contextmanager
def locked():
    root = ops().safe_path(directory())
    fs.ensure_directory(root)
    lock = ops().safe_path(root / "lock")
    with fs.parent_fd(lock) as parent:
        fd = os.open(lock.name if parent is not None else lock,
                     os.O_CREAT | os.O_RDWR | fs.NOFOLLOW, 0o600, dir_fd=parent)
        try:
            if os.fstat(fd).st_nlink != 1 or not __import__("stat").S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Archivo de bloqueo inválido")
            if fs.LINUX:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                import msvcrt
                if not os.fstat(fd).st_size:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            yield
        finally:
            os.close(fd)


def read():
    path = ops().safe_path(pending_path())
    if not path.exists():
        return None
    try:
        payload = fs.read_file(path, MAX_RECORD)
        record = json.loads(payload)
        plan = record["plan"]
        item = recorded_component(plan)
        if (record["schema"] != 1 or not UUID.fullmatch(record["id"])
                or type(record["revision"]) is not int or record["revision"] < 1
                or plan["acción"] not in {"install", "remove", "restore"}
                or str(ops().known_paths(item)[plan["copia"]]) != plan["ruta"]):
            raise ValueError("identidad o catálogo no corresponden")
        required = {"phase", "step", "created", "backup_name", "backup_manifest", "backup_metadata",
                    "desired", "prepared", "backup_ready", "applied", "resource_after", "resource_started",
                    "resource_result", "resource_rollback_target", "resource_recovered", "recovery", "cleaned",
                    "retention_started", "retention_done", "outcome", "report_content"}
        if not required <= record.keys() or record["phase"] not in {"PREPARE", "BACKUP", "APPLY_FILES", "RESOURCE", "CLEANUP", "REPORT", "CLOSED"}:
            raise ValueError("estructura incompleta")
        if (not isinstance(record["desired"], dict) or set(record["desired"]) - {"active", "marker"}
                or not all(valid_manifest(value) for value in record["desired"].values())
                or not valid_manifest(plan["archivos actuales"])
                or not valid_manifest(plan.get("marcador anterior"))
                or not valid_manifest(record["backup_manifest"])
                or not isinstance(record["backup_name"], str)
                or record["outcome"] not in {None, "completed", "rolled_back"}):
            raise ValueError("estado de objetos inválido")
        for name in ("prepared", "backup_ready", "resource_started"):
            if type(record[name]) is not bool:
                raise ValueError("estado booleano inválido")
        for name in ("applied", "cleaned", "retention_started", "retention_done"):
            if not isinstance(record[name], list) or not all(isinstance(entry, str) for entry in record[name]):
                raise ValueError("estado de pasos inválido")
        for candidate in plan.get("retención revisada", []):
            if not ops().backups.BACKUP_NAME_PATTERN.fullmatch(candidate["nombre"]) or not valid_manifest(candidate["archivos"]) or not valid_manifest(candidate["metadatos"]):
                raise ValueError("candidato de retención inválido")
        if set(record["retention_started"]) - {c["nombre"] for c in plan.get("retención revisada", [])}:
            raise ValueError("retención sin revisión")
        if set(plan["preferencias"]) != ops().preferences.DEFAULTS.keys():
            raise ValueError("Preferencias del expediente inválidas")
        ops().preferences.validated(plan["preferencias"])
        if record["backup_name"] and item["type"] == "integration" and not ops().backups.BACKUP_NAME_PATTERN.fullmatch(record["backup_name"]):
            raise ValueError("nombre de respaldo inválido")
        if record["backup_name"] and item["type"] == "frontend" and record["backup_name"] != record["id"]:
            raise ValueError("identidad de respaldo inválida")
        record["_loaded_digest"] = hashlib.sha256(payload).hexdigest()
        return record
    except (KeyError, TypeError, ValueError, OSError, StopIteration, AttributeError, RecursionError) as error:
        raise ValueError("Expediente pendiente no verificable; conserva el registro para revisión manual.") from error


def completion_reserve(record):
    """Reserve the variable parts of the final report and retention progress."""
    if record["report_content"] is not None or record["phase"] not in {"PREPARE", "BACKUP"}:
        return 0
    plan = record["plan"]
    candidates = [entry["nombre"] for entry in plan.get("retención revisada", [])]
    variable = [str(plan.get("referencias", "")), plan.get("efectos y pasos pendientes", ""),
                candidates, candidates, str(candidates)]
    # Allow for the report's fixed fields, paths, hashes and recovery/resource steps.
    return REPORT_FIXED_RESERVE + len(json.dumps(variable, ensure_ascii=False).encode("utf-8"))


def write(record, step, phase=None):
    previous_digest = record.get("_loaded_digest")
    if record["revision"] and hashlib.sha256(fs.read_file(pending_path(), MAX_RECORD)).hexdigest() != previous_digest:
        raise ValueError("El expediente persistido cambió durante la operación")
    record["revision"] += 1
    if phase:
        record["phase"] = phase
    record["step"] = step
    payload = json.dumps({key: value for key, value in record.items() if key != "_loaded_digest"}, ensure_ascii=False, sort_keys=True).encode("utf-8")
    reserve = completion_reserve(record)
    if reserve > MAX_AUXILIARY_FILE or len(payload) + reserve > MAX_RECORD:
        raise ValueError("El expediente supera su capacidad; no se ejecutó el siguiente efecto.")
    fs.write_atomic(pending_path(), payload, replace=record["revision"] > 1)
    record["_loaded_digest"] = hashlib.sha256(payload).hexdigest()


def old_artifacts():
    leftovers = []
    root = directory()
    if root.is_dir() and not root.is_symlink():
        leftovers.extend(root.glob(".pending.json.*.tmp"))
    for item in ops().catalog():
        for path in ops().known_paths(item).values():
            ops().safe_path(path.parent)
            if path.parent.is_dir():
                for pattern in (path.name + ".ui_manager_*", path.name + ".ui-manager-*", "." + path.name + ".ui-manager.*"):
                    leftovers.extend(path.parent.glob(pattern))
            marker = marker_path(item, {"acción": "install", "ruta": str(path)})
            if marker and marker.parent.is_dir():
                ops().safe_path(marker.parent)
                leftovers.extend(marker.parent.glob(marker.name + ".ui-manager-*"))
                leftovers.extend(marker.parent.glob("." + marker.name + ".ui-manager-*.tmp"))
        if item["type"] == "integration":
            roots = [ops().backup_root(item)]
        else:
            roots = [ops().safe_path(ops().ROOT / "ui-manager/card-backups" / item["id"])]
        for backup_root in roots:
            if backup_root.is_dir():
                leftovers.extend(backup_root.glob(".ui-manager-backup-*"))
                leftovers.extend(backup_root.glob(".ui-manager-prune-*"))
                leftovers.extend(backup_root.glob(".*.json.*.tmp"))
    return sorted(set(map(str, leftovers)))


def status():
    try:
        record = read()
        if record:
            return {"estado": "Recuperación pendiente", "id": record["id"], "componente": record["plan"]["nombre"],
                    "operación": record["plan"]["acción"], "fase": record["phase"], "paso": record["step"]}
        leftovers = old_artifacts()
        if leftovers:
            return {"estado": "Restos sin expediente verificable", "rutas": leftovers}
    except (ValueError, OSError) as error:
        return {"estado": "Expediente o rutas no verificables", "detalle": str(error)}
    return None


def require_idle():
    if status():
        raise ValueError("Hay una recuperación pendiente; revisa el expediente antes de otro mantenimiento.")


def marker_path(item, plan):
    if plan["acción"] == "remove":
        return None
    if item["type"] == "frontend":
        return Path(plan["ruta"]).parent / "version"
    return ops().ROOT / "ui-manager/state" / (item["integration_id"] + ".version")


def role_paths(record):
    plan = record["plan"]
    item = ops().component(plan["id"])
    active = ops().safe_path(ops().known_paths(item)[plan["copia"]])
    result = {"active": active}
    marker = marker_path(item, plan)
    if marker:
        result["marker"] = ops().safe_path(marker)
    for key, path in list(result.items()):
        for role in ("stage", "previous", "discard", "rollback"):
            result[key + "_" + role] = ops().safe_path(path.with_name(path.name + f".ui-manager-{role}-{record['id']}"))
    if record["backup_name"]:
        root = (ops().backup_root(item) if item["type"] == "integration"
                else ops().ROOT / "ui-manager/card-backups" / item["id"])
        result["backup"] = ops().safe_path(root / record["backup_name"])
        result["backup_stage"] = ops().safe_path(root / (".ui-manager-backup-" + record["id"]))
        if item["type"] == "integration":
            result["backup_meta"] = ops().safe_path(result["backup"].with_suffix(".json"))
    for name in record.get("retention_started", []):
        if item["type"] != "integration" or not ops().backups.BACKUP_NAME_PATTERN.fullmatch(name):
            raise ValueError("Ruta de retención inválida en expediente")
        root = ops().backup_root(item)
        result["prune_" + name] = ops().safe_path(root / f".ui-manager-prune-{record['id']}-{name}")
        result["prune_meta_" + name] = ops().safe_path(root / f".ui-manager-prune-{record['id']}-{name}.json")
    result["report"] = ops().safe_path(ops().ROOT / "ui-manager/operation-reports" / (record["id"] + ".txt"))
    return result


def observe(record):
    return {role: snapshot(path) for role, path in role_paths(record).items()}


def intent(record, name, phase=None):
    write(record, "intención: " + name, phase)


def done(record, name):
    write(record, "verificado: " + name)


def move(record, source, target, expected, name):
    if snapshot(source) != expected or expected is None or snapshot(target) is not None:
        raise ValueError(f"Precondiciones cambiaron: {name}")
    intent(record, name)
    if snapshot(source) != expected or snapshot(target) is not None:
        raise ValueError(f"Precondiciones cambiaron: {name}")
    fs.rename_exclusive(source, target)
    if snapshot(target) != expected or snapshot(source) is not None:
        raise ValueError(f"Resultado de movimiento no verificable: {name}")
    done(record, name)


def copy(record, source, target, expected, name):
    intent(record, name)
    minimum = record["plan"]["preferencias"]["minimum_free_space_mb"] * 1024 * 1024
    ops().check_space(target, expected, minimum)
    fs.copy_verified(source, target, expected)
    done(record, name)


def begin(plan):
    item = ops().component(plan["id"])
    operation_id = uuid.uuid4().hex
    backup = ""
    if plan["archivos actuales"] is not None and not plan.get("instalación actual coincide"):
        backup = (ops().backups.next_backup_name(ops().backup_root(item)) if item["type"] == "integration"
                  else operation_id)
    record = {"schema": 1, "id": operation_id, "revision": 0, "plan": plan,
              "created": datetime.now(timezone.utc).isoformat(), "phase": "PREPARE", "step": "",
              "backup_name": backup, "backup_manifest": None, "backup_metadata": None,
              "desired": {}, "prepared": False, "backup_ready": not backup, "applied": [],
              "resource_after": None, "resource_started": False, "resource_result": "", "resource_rollback_target": None,
              "resource_recovered": None, "recovery": None,
              "cleaned": [], "retention_started": [], "retention_done": [], "outcome": None, "report_content": None}
    if any(snapshot(path) is not None for key, path in role_paths(record).items() if key not in {"active", "marker"}):
        raise ValueError("Existe una ruta reservada para la operación")
    write(record, "inicio confirmado")
    return record


def prepare(record):
    plan = record["plan"]
    item = ops().component(plan["id"])
    paths = role_paths(record)
    intent(record, "preparar archivos", "PREPARE")
    if plan["acción"] == "install":
        from compatibility_utils import fetch_home_assistant_version, is_version_at_least
        options = {entry["option"]: entry["id"] == item["id"] for entry in ops().catalog()}
        options.update(plan["preferencias"])
        for name in ("diagnostics", "reports", "state", "backups"):
            snapshot(ops().ROOT / "ui-manager" / name)
        code, output = ops().run_script("preflight.py", [ops().CATALOG, "--mode", "MANTENIMIENTO"], options)
        if code:
            raise ValueError("Diagnóstico bloqueó la instalación. " + output[-2000:])
        if item.get("min_home_assistant") and not is_version_at_least(fetch_home_assistant_version(), item["min_home_assistant"]):
            raise ValueError(f"El componente requiere Core {item['min_home_assistant']} o posterior")
        if plan.get("instalación actual coincide"):
            record["desired"]["active"] = plan["archivos actuales"]
            if item["type"] == "integration":
                record["desired"]["marker"] = plan["marcador anterior"]
                record["prepared"] = True
                done(record, "verificación de integración")
                return
            version = item["version"]
        else:
            version = stage_download(record, item, paths)
    elif plan["acción"] == "restore":
        info = ops().validated_backup(item, plan["respaldo"])
        if snapshot(info.path) != plan["archivos del respaldo"] or snapshot(info.path.with_suffix(".json")) != plan["metadatos del respaldo"]:
            raise ValueError("Respaldo seleccionado cambiado")
        record["desired"]["active"] = plan["archivos del respaldo"]
        write(record, "huella de restauración verificada")
        copy(record, info.path, paths["active_stage"], record["desired"]["active"], "crear staging restauración")
        version = info.version
    else:
        record["desired"]["active"] = None
        version = None
    if "marker" in paths:
        content = (version + "\n").encode()
        if plan["contenido marcador"] == content.hex():
            record["desired"]["marker"] = plan["marcador anterior"]
        else:
            intent(record, "preparar marcador")
            fs.write_atomic(paths["marker_stage"], content, mode=0o644)
            record["desired"]["marker"] = snapshot(paths["marker_stage"])
    record["prepared"] = True
    done(record, "preparación")


def stage_download(record, item, paths):
    import component_manager as manager

    with tempfile.TemporaryDirectory(prefix="ui-manager-download-") as tmp:
        root = Path(tmp)
        archive = root / "package"
        if not manager.download(item["url"], archive):
            raise ValueError("Falló la descarga")
        if item["type"] == "integration":
            extracted = root / "extracted"
            extracted.mkdir()
            manager.safe_extract_zip(archive, extracted)
            source = manager.find_integration_source(extracted, item["source_folder"])
            if source is None:
                raise ValueError("ZIP sin la integración esperada")
            manifest = ops().backups.read_json(source / "manifest.json")
            if manifest.get("domain") != item["integration_id"] or manifest.get("version") != item["version"]:
                raise ValueError("Manifest de descarga no corresponde")
            checksum = ops().calculate_tree_sha256(source)
        else:
            source = archive
            source.chmod(0o644)
            checksum = ops().calculate_file_sha256(source)
        if checksum != item["sha256"]:
            raise ValueError("Huella de descarga no coincide con catálogo")
        desired = fs.snapshot(source)
        record["desired"]["active"] = desired
        write(record, "huella de descarga verificada")
        copy(record, source, paths["active_stage"], desired, "crear staging activo")
    return item["version"]


def backup_valid(record):
    if not record["backup_name"]:
        return True
    paths = role_paths(record)
    if record["backup_manifest"] is None or snapshot(paths["backup"]) != record["backup_manifest"]:
        return False
    if "backup_meta" in paths:
        try:
            return fs.read_file(paths["backup_meta"], MAX_AUXILIARY_FILE) == record["backup_metadata"].encode()
        except (OSError, ValueError):
            return False
    return True


def prepare_backup(record):
    if not record["backup_name"]:
        return
    plan = record["plan"]
    item = recorded_component(plan)
    paths = role_paths(record)
    before = plan["archivos actuales"]
    if backup_valid(record):
        record["backup_ready"] = True
        done(record, "respaldo publicado")
        return
    if not (snapshot(paths["backup"]) is None and snapshot(paths["backup_stage"]) is None):
        raise ValueError("Respaldo parcial o no verificable; conserva la evidencia")
    if snapshot(paths["active"]) != before:
        raise ValueError("El activo cambió antes del respaldo")
    intent(record, "preparar respaldo", "BACKUP")
    if item["type"] == "integration":
        manifest = ops().backups.read_json(paths["active"] / "manifest.json")
        if manifest.get("domain") != item["integration_id"] or not manifest.get("version"):
            raise ValueError("Manifest no corresponde al componente")
        checksum = ops().calculate_tree_sha256(paths["active"])
        metadata = {"schema_version": 2, "created_at": record["created"], "operation_id": record["id"],
                    "component_id": item["id"], "component_name": item["name"], "integration_id": item["integration_id"],
                    "reason": "pre_" + plan["acción"], "version": manifest["version"],
                    "health": "GOOD" if checksum == item["sha256"] else "UNKNOWN", "sha256": checksum,
                    "expected_sha256": item["sha256"], "full_snapshot_sha256": ops().fingerprint(before)}
        record["backup_manifest"] = before
        record["backup_metadata"] = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        write(record, "metadatos del respaldo previstos")
        copy(record, paths["active"], paths["backup_stage"], before, "copiar respaldo")
        intent(record, "publicar metadatos respaldo")
        fs.write_atomic(paths["backup_meta"], record["backup_metadata"].encode())
        done(record, "metadatos respaldo")
    else:
        fs.ensure_directory(paths["backup_stage"])
        copy(record, paths["active"], paths["backup_stage"] / paths["active"].name, before, "copiar tarjeta")
        if "marker" in paths and plan["marcador anterior"] is not None:
            copy(record, paths["marker"], paths["backup_stage"] / "version", plan["marcador anterior"], "respaldar marcador")
        intent(record, "escribir revisión del recurso")
        fs.write_atomic(paths["backup_stage"] / "resource-review.json",
                        json.dumps(plan.get("recursos", {}), ensure_ascii=False).encode())
        record["backup_manifest"] = snapshot(paths["backup_stage"])
        done(record, "respaldo tarjeta preparado")
    fs.sync_tree(paths["backup_stage"], record["backup_manifest"])
    move(record, paths["backup_stage"], paths["backup"], record["backup_manifest"], "publicar respaldo")
    if not backup_valid(record):
        raise ValueError("El nuevo respaldo no pudo verificarse")
    record["backup_ready"] = True
    done(record, "respaldo completo")


def before_value(record, key):
    return record["plan"]["archivos actuales" if key == "active" else "marcador anterior"]


def apply_slot(record, key, paths):
    before, desired = before_value(record, key), record["desired"][key]
    active, stage, previous = paths[key], paths[key + "_stage"], paths[key + "_previous"]
    value = snapshot(active)
    if value == desired:
        if before != desired and key not in record["applied"]:
            if (before is not None and snapshot(previous) != before) or (desired is not None and snapshot(stage) is not None):
                raise ValueError(f"No se puede atribuir el estado actual a la operación: {key}")
        if key not in record["applied"]:
            record["applied"].append(key)
            done(record, "estado verificado " + key)
        return
    if value == before and before is not None:
        move(record, active, previous, before, "conservar anterior " + key)
        value = snapshot(active)
    if value is not None or (before is not None and snapshot(previous) != before):
        raise ValueError(f"Estado incompatible con la publicación: {key}")
    if desired is not None:
        move(record, stage, active, desired, "activar " + key)
    if snapshot(active) != desired:
        raise ValueError(f"Resultado no verificable: {active}")
    record["applied"].append(key)
    done(record, "estado verificado " + key)


def resource_plan(record):
    import register_resource as resources
    plan = record["plan"]
    item = recorded_component(plan)
    if item["type"] != "frontend" or plan["copia"] != "ui_manager":
        return None
    raw = plan.get("recursos", {}).get("recursos encontrados")
    if raw is None or len(raw) > 1:
        if plan["acción"] == "remove":
            return None  # The existing removal workflow leaves ambiguous resources for manual review.
        raise ValueError("No se pudo revisar un recurso único de Lovelace")
    previous = resources.normalized(raw)
    if previous and not previous[0]["id"]:
        raise ValueError("Recurso sin identificador")
    desired = [] if plan["acción"] == "remove" else [{"id": previous[0]["id"] if previous else "",
                 "url": f"{item['resource_url']}?v={item['version']}", "type": item["resource_type"]}]
    return item["resource_url"], previous, desired


def apply_resource(record, rollback=False):
    import register_resource as resources
    if rollback and not record["resource_started"]:
        record["resource_result"] = "La operación no había modificado recursos."
        return
    planned = resource_plan(record)
    if planned is None:
        record["resource_result"] = "Recursos ajenos, ambiguos o no aplicables: revisión manual si corresponde."
        return
    base, before, after = planned
    current = resources.current(base)
    if rollback:
        if current == before or current == record["resource_recovered"]:
            return
        if record["resource_rollback_target"] is not None and resources.corresponds(current, record["resource_rollback_target"]):
            record["resource_recovered"] = current
            record["resource_result"] = "Recurso anterior recuperado y verificado: " + json.dumps(current, ensure_ascii=False)
            done(record, "recurso Lovelace")
            return
        source = record["resource_after"] or after
        if not resources.corresponds(current, source):
            raise ValueError("Recurso modificado externamente; se conservó")
        target = before
        if not current and before:
            target = [{**before[0], "id": ""}]  # Core assigns a new ID on recreation.
        record["resource_rollback_target"] = target
        intent(record, "recuperar recurso Lovelace", "RESOURCE")
        result = resources.change_verified(base, current, target)
        record["resource_recovered"] = result
        record["resource_result"] = "Recurso anterior recuperado y verificado: " + json.dumps(result, ensure_ascii=False)
    else:
        if current != before and not resources.corresponds(current, after):
            raise ValueError("Recurso modificado externamente; se conservó")
        record["resource_started"] = True
        intent(record, "cambio del recurso Lovelace", "RESOURCE")
        result = resources.change_verified(base, before, after)
        record["resource_after"] = result
        record["resource_result"] = ("Recurso retirado mediante Core" if not after else "Recurso configurado mediante Core")
    done(record, "recurso Lovelace")


def apply(record):
    if not record["prepared"] or not backup_valid(record):
        raise ValueError("Preparación o respaldo no verificable")
    paths = role_paths(record)
    if record["recovery"] is None and ops().preferences.effective() != record["plan"]["preferencias"]:
        raise ValueError("Las preferencias cambiaron durante la operación")
    planned = resource_plan(record)
    if planned is not None:
        import register_resource as resources
        base, before, after = planned
        current = resources.current(base)
        if current != before and not (record["resource_started"] and resources.corresponds(current, after)):
            raise ValueError("El recurso cambió antes de aplicar los archivos")
    write(record, "aplicación de archivos", "APPLY_FILES")
    for key in record["desired"]:
        apply_slot(record, key, paths)
    apply_resource(record)
    for key, expected in record["desired"].items():
        if snapshot(paths[key]) != expected:
            raise ValueError(f"Estado final cambiado: {key}")
    if not backup_valid(record):
        raise ValueError("El respaldo final cambió")
    record["outcome"] = "completed"
    done(record, "archivos y recurso")


def rollback_slot(record, key, paths):
    old = before_value(record, key)
    active, previous, discard = paths[key], paths[key + "_previous"], paths[key + "_discard"]
    current = snapshot(active)
    if current == old:
        return
    desired = record["desired"].get(key)
    if current is not None and (current != desired or desired is None):
        raise ValueError(f"Cambio externo en {active}; se conservó")
    recovery = paths[key + "_rollback"]
    if old is not None and snapshot(previous) != old and snapshot(recovery) is None:
        if key == "active" and backup_valid(record) and record["backup_name"]:
            item = ops().component(record["plan"]["id"])
            source = paths["backup"] if item["type"] == "integration" else paths["backup"] / active.name
            copy(record, source, recovery, old, "preparar recuperación del activo")
        elif key == "marker" and record["plan"].get("contenido marcador") is not None:
            intent(record, "preparar recuperación del marcador")
            fs.write_atomic(recovery, bytes.fromhex(record["plan"]["contenido marcador"]), mode=old[0][4])
            done(record, "marcador recuperable")
        else:
            raise ValueError("No hay copia anterior verificable; conserva los archivos disponibles")
    source = previous if old is not None and snapshot(previous) == old else recovery
    if old is not None and snapshot(source) != old:
        raise ValueError("Staging de recuperación no verificable")
    if current is not None:
        move(record, active, discard, desired, "preservar contenido nuevo " + key)
    if old is not None:
        move(record, source, active, old, "restaurar desde copia verificada " + key)


def rollback(record):
    paths = role_paths(record)
    write(record, "restaurar estado anterior", "APPLY_FILES")
    for key in ("active", "marker"):
        if key in paths:
            rollback_slot(record, key, paths)
    apply_resource(record, rollback=True)
    for key in ("active", "marker"):
        if key in paths and snapshot(paths[key]) != before_value(record, key):
            raise ValueError(f"Estado anterior no verificable: {key}")
    record["outcome"] = "rolled_back"
    done(record, "estado anterior")


def cleanup(record, reviewed=None):
    paths = role_paths(record)
    rolled_back = record["outcome"] == "rolled_back"
    write(record, "limpieza de objetos propios", "CLEANUP")
    for key in ("active", "marker"):
        if key not in paths:
            continue
        before, desired = before_value(record, key), record["desired"].get(key)
        if snapshot(paths[key]) != (before if rolled_back else desired):
            raise ValueError("El activo cambió antes de limpiar; se conservaron los temporales")
        for role, expected in (("stage", desired), ("previous", before), ("discard", desired), ("rollback", before)):
            name = key + "_" + role
            path = paths[name]
            actual = snapshot(path)
            if actual is None:
                continue
            if name in record["cleaned"]:
                raise ValueError("Apareció un objeto después de su limpieza")
            if not rolled_back and key == "active" and before is not None and before != desired and not backup_valid(record):
                raise ValueError("No se limpia la copia anterior sin otro respaldo verificable")
            if rolled_back and reviewed is not None and (expected is None or (role == "stage" and not record["prepared"])):
                expected = reviewed.get(name)  # Explicitly reviewed incomplete staging.
            if expected is None or (actual != expected and (reviewed is None or any(entry not in expected for entry in actual))):
                raise ValueError(f"Temporal no verificable: {path}")
            intent(record, "limpiar " + name)
            fs.remove_verified(path, expected, partial=reviewed is not None)
            record["cleaned"].append(name)
            done(record, "limpieza " + name)
    if rolled_back and "backup_stage" in paths and snapshot(paths["backup_stage"]) is not None:
        expected = reviewed.get("backup_stage") if reviewed else None
        if expected is None or snapshot(paths["backup_stage"]) != expected:
            raise ValueError("Respaldo parcial no revisado; se conservó")
        intent(record, "limpiar respaldo parcial identificado")
        fs.remove_verified(paths["backup_stage"], expected)
        record["cleaned"].append("backup_stage")
        done(record, "limpieza respaldo parcial")
    if rolled_back and "backup_meta" in paths and snapshot(paths["backup"]) is None and snapshot(paths["backup_meta"]) is not None:
        expected = reviewed.get("backup_meta") if reviewed else None
        if expected is None or snapshot(paths["backup_meta"]) != expected:
            raise ValueError("Metadatos huérfanos no revisados")
        intent(record, "limpiar metadatos de respaldo no publicado")
        fs.unlink(paths["backup_meta"], expected)
        record["cleaned"].append("backup_meta")
        done(record, "metadatos huérfanos")


def retention(record):
    plan = record["plan"]
    if plan["acción"] != "install" or plan.get("instalación actual coincide") or record["recovery"] is not None:
        return
    item = ops().component(plan["id"])
    if item["type"] != "integration" or not backup_valid(record) or ops().preferences.effective() != plan["preferencias"]:
        return
    for candidate in plan.get("retención revisada", []):
        name = candidate["nombre"]
        if not ops().backups.BACKUP_NAME_PATTERN.fullmatch(name) or name == record["backup_name"]:
            raise ValueError("Candidato de retención no autorizado")
        path = ops().safe_path(ops().backup_root(item) / name)
        meta = ops().safe_path(path.with_suffix(".json"))
        if snapshot(path) != candidate["archivos"] or snapshot(meta) != candidate["metadatos"]:
            continue  # A changed old backup is preserved.
        record["retention_started"].append(name)
        intent(record, "retención de respaldo " + name, "CLEANUP")
        paths = role_paths(record)
        quarantine = paths["prune_" + name]
        quarantine_meta = paths["prune_meta_" + name]
        move(record, path, quarantine, candidate["archivos"], "aislar respaldo de retención " + name)
        if candidate["metadatos"] is not None:
            move(record, meta, quarantine_meta, candidate["metadatos"], "aislar metadata de retención " + name)
        intent(record, "limpiar respaldo de retención " + name)
        fs.remove_verified(quarantine, candidate["archivos"])
        if candidate["metadatos"] is not None:
            fs.unlink(quarantine_meta, candidate["metadatos"])
        record["retention_done"].append(name)
        done(record, "retención " + name)


def finish_started_retention(record, reviewed):
    """Only reconcile quarantine that was explicitly started before interruption."""
    item = ops().component(record["plan"]["id"])
    paths = role_paths(record)
    for name in record["retention_started"]:
        if name in record["retention_done"]:
            continue
        candidate = next((c for c in record["plan"].get("retención revisada", []) if c["nombre"] == name), None)
        if candidate is None:
            raise ValueError("Candidato de retención sin revisión")
        path = ops().safe_path(ops().backup_root(item) / name)
        meta = path.with_suffix(".json")
        quarantine = paths["prune_" + name]
        quarantine_meta = paths["prune_meta_" + name]
        actual = snapshot(quarantine)
        actual_meta = snapshot(quarantine_meta)
        if actual is None and actual_meta is None and snapshot(path) == candidate["archivos"]:
            continue  # The original move did not happen; recovery starts no new pruning.
        if actual != reviewed.get("prune_" + name) or actual_meta != reviewed.get("prune_meta_" + name):
            raise ValueError("Cuarentena de retención cambió")
        if actual is not None and any(entry not in candidate["archivos"] for entry in actual):
            raise ValueError("Cuarentena de retención no verificable")
        if actual_meta is None and candidate["metadatos"] is not None and snapshot(path) is None:
            if snapshot(meta) == candidate["metadatos"]:
                move(record, meta, quarantine_meta, candidate["metadatos"], "aislar metadata de retención iniciada")
                actual_meta = snapshot(quarantine_meta)
            elif snapshot(meta) is not None:
                raise ValueError("Metadatos de retención modificados")
        if actual_meta is not None and actual_meta != candidate["metadatos"]:
            raise ValueError("Metadatos de cuarentena no verificables")
        if actual is not None:
            intent(record, "resolver cuarentena de retención " + name)
            fs.remove_verified(quarantine, candidate["archivos"], partial=True)
        if actual_meta is not None:
            intent(record, "resolver metadata de retención " + name)
            fs.unlink(quarantine_meta, actual_meta)
        record["retention_done"].append(name)
        done(record, "retención iniciada resuelta " + name)


def report_text(record):
    plan = record["plan"]
    paths = role_paths(record)
    if record["outcome"] == "rolled_back":
        first = f"Estado anterior recuperado: {plan['ruta']}"
    elif plan["acción"] == "remove":
        first = f"Retirado: {plan['ruta']}"
    elif plan["acción"] == "restore":
        first = f"Restaurado: {plan['ruta']}"
    else:
        first = f"Instalación / verificación completada: {plan['ruta']}"
    message = ["Informe condicionado al cierre del expediente: si el mismo identificador sigue pendiente, el resultado no está confirmado.",
               first, f"Identificador: {record['id']}", f"Inicio UTC: {record['created']}",
               f"Componente: {plan['nombre']}", f"Preferencias: {plan['preferencias']}",
               f"Resultado: {record['outcome']}",
               f"Huellas originales y finales: {ops().fingerprint(plan['archivos actuales'])} / {ops().fingerprint(snapshot(paths['active']))}"]
    if record["backup_name"] and backup_valid(record):
        message.append(f"Respaldo verificado: {paths['backup']} · Huella completa: {ops().fingerprint(record['backup_manifest'])}")
    if record["recovery"]:
        message.append("Recuperación confirmada: " + str(record["recovery"]["choice"]))
        message.append(f"Fase interrumpida: {record['recovery'].get('phase', '')} · {record['recovery'].get('step', '')}")
    message.append(f"Temporales resueltos: {record['cleaned']}")
    if "marker" in paths:
        message.append(f"Marcador anterior y actual: {ops().fingerprint(plan['marcador anterior'])} / {ops().fingerprint(snapshot(paths['marker']))}")
    if record["backup_name"] and not backup_valid(record):
        message.append("Respaldo nuevo ausente o no verificable; se comprobó el estado anterior.")
    effects = ("Estado anterior recuperado. Revisa Core si durante la operación se llegaron a activar archivos o modificar recursos."
               if record["outcome"] == "rolled_back" else plan.get("efectos y pasos pendientes", "Reinicia Core si cambió una integración o recarga el navegador si cambió una tarjeta."))
    message.extend([record["resource_result"], f"Retención aplicada: {record['retention_done']}", effects,
                    str(plan.get("referencias", ""))])
    return "\n".join(message) + "\n"


def check_close_backup(record, paths):
    if (record["outcome"] == "completed" and record["plan"]["archivos actuales"] is not None
            and not record["plan"].get("instalación actual coincide") and not record["backup_name"]):
        raise ValueError("El expediente no identifica el respaldo obligatorio; se conserva para revisión")
    if not record["backup_name"] or backup_valid(record):
        return
    if record["outcome"] == "rolled_back" and snapshot(paths["backup"]) is None:
        return  # The restored original is checked separately, even if the new backup never appeared.
    # A report may already exist after an interrupted close. Preserve our exact
    # report as unconfirmed evidence, without replacing or moving foreign bytes.
    report = paths["report"]
    observed = snapshot(report)
    content = record["report_content"]
    if observed is not None and content is not None and fs.read_file(report, MAX_AUXILIARY_FILE) == content.encode():
        if snapshot(report) == observed:
            unconfirmed = ops().safe_path(report.with_name(f".{report.name}.{uuid.uuid4().hex}.no-confirmado"))
            intent(record, "conservar reporte no confirmado " + unconfirmed.name, "REPORT")
            if snapshot(report) == observed:
                fs.rename_exclusive(report, unconfirmed)
                if snapshot(unconfirmed) != observed:
                    raise ValueError("El reporte cambió al conservar la evidencia")
                done(record, "reporte no confirmado conservado " + unconfirmed.name)
    raise ValueError("Respaldo obligatorio ausente o no verificable; se conserva el expediente")


def close(record):
    paths = role_paths(record)
    for key in ("active", "marker"):
        if key in paths:
            expected = before_value(record, key) if record["outcome"] == "rolled_back" else record["desired"][key]
            if snapshot(paths[key]) != expected:
                raise ValueError("Los archivos cambiaron antes de cerrar el expediente")
    if record["resource_started"]:
        import register_resource as resources
        planned = resource_plan(record)
        if planned:
            expected = (record["resource_recovered"] if record["resource_recovered"] is not None else planned[1]) if record["outcome"] == "rolled_back" else record["resource_after"]
            if expected is None or resources.current(planned[0]) != expected:
                raise ValueError("Los recursos cambiaron antes de cerrar el expediente")
    check_close_backup(record, paths)
    path = paths["report"]
    if record["report_content"] is None:
        record["report_content"] = report_text(record)
    content = record["report_content"].encode()
    if len(content) > MAX_AUXILIARY_FILE:
        raise ValueError("El reporte supera su capacidad; se conserva el expediente")
    intent(record, "publicar reporte", "REPORT")
    if snapshot(path) is None:
        fs.write_atomic(path, content)
    if fs.read_file(path, MAX_AUXILIARY_FILE) != content:
        raise ValueError("Reporte no verificable; conserva el expediente")
    check_close_backup(record, paths)
    write(record, "reporte verificado", "CLOSED")
    expected = snapshot(pending_path())
    check_close_backup(record, paths)
    fs.unlink(pending_path(), expected)
    return content.decode() + f"Reporte: {path}"


def execute(plan):
    with locked():
        require_idle()
        current = ops().review(plan["acción"], plan["id"], plan["copia"], plan.get("respaldo", ""))
        if current != plan:
            raise ValueError("El estado cambió desde la revisión. Vuelve a revisar.")
        record = begin(plan)
        prepare(record)
        prepare_backup(record)
        apply(record)
        cleanup(record)
        retention(record)
        return close(record)


def recovery_review():
    record = read()
    if record is None:
        raise ValueError("No hay expediente válido")
    observation = observe(record)
    verified_backup = backup_valid(record)
    resource_error = None
    try:
        planned = resource_plan(record)
    except ValueError as error:
        planned = None
        resource_error = str(error)
    resource_now = None
    resource_unavailable = False
    if planned is not None:
        import register_resource as resources
        try:
            resource_now = resources.current(planned[0])
        except Exception:
            resource_unavailable = True
    choices = []
    # An invalid required plan differs from a legitimate manual/no-resource
    # operation. Rollback can still be verified if no resource change began.
    conflict = resource_error is not None and record["resource_started"]
    complete_possible = record["prepared"] and resource_error is None
    for key in ("active", "marker"):
        if key not in observation:
            continue
        old = before_value(record, key)
        value = observation[key]
        desired = record["desired"].get(key)
        if value not in (old, desired, None):
            conflict = True
        if observation.get(key + "_previous") is not None and observation[key + "_previous"] != old:
            if outcome_can_have_partial_cleanup(record) and old is not None and all(entry in old for entry in observation[key + "_previous"]):
                pass
            else:
                conflict = True
        if observation.get(key + "_discard") is not None and observation[key + "_discard"] != desired:
            conflict = True
        if record["prepared"] and observation.get(key + "_stage") is not None and observation[key + "_stage"] != desired:
            if not (outcome_can_have_partial_cleanup(record) and desired is not None and all(entry in desired for entry in observation[key + "_stage"])):
                conflict = True
        if old is not None and value is None and record["phase"] in {"PREPARE", "BACKUP"}:
            conflict = True
        if value != desired and desired is not None and observation.get(key + "_stage") != desired:
            complete_possible = False
        if value != desired and value is None and old is not None and observation.get(key + "_previous") != old:
            complete_possible = False
        if old is not None and value != old and observation.get(key + "_previous") != old and observation.get(key + "_rollback") != old:
            if key == "active" and not (record["backup_name"] and verified_backup):
                conflict = True
            if key == "marker" and record["plan"].get("contenido marcador") is None:
                conflict = True
    if planned and not resource_unavailable:
        import register_resource as resources
        if (resource_now != planned[1] and not resources.corresponds(resource_now, record["resource_after"] or planned[2])
                and resource_now != record["resource_recovered"] and not (record["resource_rollback_target"] is not None and resources.corresponds(resource_now, record["resource_rollback_target"]))):
            conflict = True
    if resource_unavailable and record["resource_started"]:
        conflict = True
    if not conflict:
        if record["outcome"] is None or (record["outcome"] == "completed" and observation["report"] is None and not record["retention_started"]):
            choices.append("rollback")
        if not resource_unavailable and complete_possible and (verified_backup or (not record["backup_ready"] and observation.get("backup") is None and observation.get("backup_stage") is None)):
            choices.append("complete")
        if record["outcome"] == "rolled_back":
            choices = ["rollback"]
    plan = record["plan"]
    active = observation["active"]
    old = before_value(record, "active")
    previous = observation["active_previous"]
    if active is None:
        active_state = "Ausente"
    elif active == old:
        active_state = "Coincide con el estado anterior"
    elif record["prepared"] and active == record["desired"].get("active"):
        active_state = "Coincide con el contenido previsto"
    else:
        active_state = "No verificable o modificado externamente"
    if not record["backup_name"]:
        backup_state = "No se requiere respaldo nuevo"
    elif verified_backup:
        backup_state = "Publicado y verificado"
    elif observation.get("backup") is not None:
        backup_state = "Publicado, pero no verificable"
    elif record["backup_ready"]:
        backup_state = "Ausente: el respaldo publicado ya no está disponible"
    else:
        backup_state = "Sin publicar (puede haber una copia parcial)"
    return {"id": record["id"], "revision": record["revision"], "componente": plan["nombre"],
            "acción": plan["acción"], "existía instalación": old is not None,
            "solo verificación": bool(plan.get("instalación actual coincide")),
            "estado instalación": active_state,
            "estado anterior": ("Original conservado en la instalación actual" if previous is None and old is not None and active == old else
                                "Ausente" if previous is None else
                                "Verificada" if previous == old else "Parcial o no verificable"),
            "estado respaldo": backup_state,
            "recursos previstos": {"ruta": planned[0], "antes": planned[1], "después": planned[2]}
                if planned else plan.get("recursos"),
            "error planificación recursos": resource_error,
            "recursos no disponibles": resource_unavailable,
            "fase": record["phase"], "paso": record["step"], "opciones": choices,
            "objetos": observation, "recurso": resource_now,
            "detalle": "Conflicto: conserva los datos y revisa manualmente." if conflict else "Verifica los objetos y confirma una sola alternativa."}


def outcome_can_have_partial_cleanup(record):
    return record["outcome"] is not None and record["phase"] in {"CLEANUP", "REPORT", "CLOSED"}


def recover(review, choice):
    with locked():
        current = recovery_review()
        if current != review or choice not in current["opciones"]:
            raise ValueError("El expediente o sus objetos cambiaron; vuelve a revisar")
        record = read()
        record["recovery"] = {"choice": choice, "revision": current["revision"], "phase": current["fase"], "step": current["paso"]}
        write(record, "recuperación confirmada")
        if choice == "rollback" and record["outcome"] != "rolled_back":
            rollback(record)
        elif choice == "complete" and record["outcome"] is None:
            prepare_backup(record)
            apply(record)
        cleanup(record, reviewed=current["objetos"])
        finish_started_retention(record, current["objetos"])
        return close(record)
